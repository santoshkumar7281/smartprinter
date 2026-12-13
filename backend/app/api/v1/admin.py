from datetime import timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from app.api.deps import require_platform_admin
from app.core.config import get_settings
from app.db.base import utcnow
from app.db.session import get_db
from app.models.printer import Printer
from app.models.printing import PrintRequest
from app.models.shop import Shop, SubscriptionPlan, SupportRequest
from app.models.user import User
from app.schemas.admin import (
    AdminShopSummaryResponse,
    AdminShopUpdateRequest,
    PlatformHealthResponse,
    SubscriptionPlanCreateRequest,
    SubscriptionPlanResponse,
    SupportContactResponse,
    SupportContactUpdateRequest,
)
from app.services.audit import record_audit_log
from app.services.billing import is_desktop_online
from app.services.realtime import realtime_hub
from app.storage.service import get_storage_backend

router = APIRouter(prefix="/admin", tags=["Platform Administration"])


@router.get("/health", response_model=PlatformHealthResponse)
def get_platform_health(
    _admin: User = Depends(require_platform_admin),
    db: Session = Depends(get_db),
):
    db_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_ok = False

    storage_ok = True
    try:
        storage = get_storage_backend()
        storage.exists("__healthcheck__")
    except Exception:
        storage_ok = False

    settings = get_settings()
    ws_counts = realtime_hub.counts()
    since_24h = utcnow() - timedelta(hours=24)

    total_shops = db.query(func.count(Shop.id)).scalar() or 0
    active_shops = (
        db.query(func.count(Shop.id))
        .filter(Shop.status == "active", Shop.is_active.is_(True))
        .scalar()
        or 0
    )
    suspended_shops = db.query(func.count(Shop.id)).filter(Shop.status == "suspended").scalar() or 0
    total_users = db.query(func.count(User.id)).scalar() or 0
    total_requests = db.query(func.count(PrintRequest.id)).scalar() or 0
    requests_24h = (
        db.query(func.count(PrintRequest.id))
        .filter(PrintRequest.created_at >= since_24h)
        .scalar()
        or 0
    )
    open_support = (
        db.query(func.count(SupportRequest.id))
        .filter(SupportRequest.status.in_(["open", "in_progress"]))
        .scalar()
        or 0
    )

    return PlatformHealthResponse(
        status="healthy" if (db_ok and storage_ok) else "degraded",
        database_ok=db_ok,
        storage_ok=storage_ok,
        redis_configured=bool(settings.redis_url),
        active_ws_shop_connections=ws_counts["shop_connections"],
        active_ws_customer_connections=ws_counts["customer_connections"],
        total_shops=total_shops,
        active_shops=active_shops,
        suspended_shops=suspended_shops,
        total_users=total_users,
        total_requests=total_requests,
        requests_last_24h=requests_24h,
        open_support_requests=open_support,
        server_time_utc=utcnow(),
    )


@router.get("/shops", response_model=List[AdminShopSummaryResponse])
def admin_list_shops(
    status_filter: Optional[str] = None,
    _admin: User = Depends(require_platform_admin),
    db: Session = Depends(get_db),
):
    """Returns shop operational metadata only. Never exposes customer documents."""
    q = db.query(Shop)
    if status_filter:
        q = q.filter(Shop.status == status_filter)
    shops = q.order_by(Shop.created_at.desc()).all()

    results: List[AdminShopSummaryResponse] = []
    for s in shops:
        req_count = db.query(func.count(PrintRequest.id)).filter(PrintRequest.shop_id == s.id).scalar() or 0
        printer_count = db.query(func.count(Printer.id)).filter(Printer.shop_id == s.id).scalar() or 0
        results.append(
            AdminShopSummaryResponse(
                id=s.id,
                slug=s.slug,
                name=s.name,
                owner_name=s.owner_name,
                business_email=s.business_email,
                city=s.city,
                state=s.state,
                status=s.status,
                is_active=s.is_active,
                subscription_status=s.subscription_status,
                subscription_plan_name=s.subscription_plan.name if s.subscription_plan else None,
                onboarding_completed=s.onboarding_completed,
                desktop_online=is_desktop_online(s),
                total_requests=req_count,
                total_printers=printer_count,
                created_at=s.created_at,
            )
        )
    return results


@router.patch("/shops/{shop_id}", response_model=AdminShopSummaryResponse)
def admin_update_shop(
    shop_id: str,
    payload: AdminShopUpdateRequest,
    request: Request,
    admin: User = Depends(require_platform_admin),
    db: Session = Depends(get_db),
):
    shop = db.get(Shop, shop_id)
    if shop is None:
        raise HTTPException(status_code=404, detail="Shop not found.")

    data = payload.model_dump(exclude_unset=True)
    if "status" in data:
        shop.status = data["status"]
        if data["status"] == "suspended":
            shop.is_active = False
        elif data["status"] == "active" and "is_active" not in data:
            shop.is_active = True
    if "is_active" in data:
        shop.is_active = data["is_active"]
    if "subscription_status" in data:
        shop.subscription_status = data["subscription_status"]
    if "subscription_plan_id" in data:
        if data["subscription_plan_id"]:
            plan = db.get(SubscriptionPlan, data["subscription_plan_id"])
            if plan is None:
                raise HTTPException(status_code=404, detail="Subscription plan not found.")
        shop.subscription_plan_id = data["subscription_plan_id"]

    record_audit_log(
        db,
        shop_id=shop.id,
        actor_user_id=admin.id,
        actor_type="platform_admin",
        action="admin.shop_updated",
        resource_type="shop",
        resource_id=shop.id,
        metadata=data,
        request=request,
    )
    db.commit()
    db.refresh(shop)

    req_count = db.query(func.count(PrintRequest.id)).filter(PrintRequest.shop_id == shop.id).scalar() or 0
    printer_count = db.query(func.count(Printer.id)).filter(Printer.shop_id == shop.id).scalar() or 0
    return AdminShopSummaryResponse(
        id=shop.id,
        slug=shop.slug,
        name=shop.name,
        owner_name=shop.owner_name,
        business_email=shop.business_email,
        city=shop.city,
        state=shop.state,
        status=shop.status,
        is_active=shop.is_active,
        subscription_status=shop.subscription_status,
        subscription_plan_name=shop.subscription_plan.name if shop.subscription_plan else None,
        onboarding_completed=shop.onboarding_completed,
        desktop_online=is_desktop_online(shop),
        total_requests=req_count,
        total_printers=printer_count,
        created_at=shop.created_at,
    )


@router.get("/plans", response_model=List[SubscriptionPlanResponse])
def admin_list_plans(
    _admin: User = Depends(require_platform_admin),
    db: Session = Depends(get_db),
):
    plans = db.query(SubscriptionPlan).order_by(SubscriptionPlan.monthly_price_inr.asc()).all()
    return [
        SubscriptionPlanResponse(
            id=p.id,
            code=p.code,
            name=p.name,
            description=p.description,
            monthly_price_inr=p.monthly_price_inr,
            max_printers=p.max_printers,
            max_employees=p.max_employees,
            max_monthly_requests=p.max_monthly_requests,
            features_json=p.features_json or [],
            is_active=p.is_active,
        )
        for p in plans
    ]


@router.post("/plans", response_model=SubscriptionPlanResponse, status_code=201)
def admin_create_plan(
    payload: SubscriptionPlanCreateRequest,
    _admin: User = Depends(require_platform_admin),
    db: Session = Depends(get_db),
):
    if db.query(SubscriptionPlan).filter(SubscriptionPlan.code == payload.code.lower()).first():
        raise HTTPException(status_code=409, detail="Plan code already exists.")
    plan = SubscriptionPlan(
        code=payload.code.lower(),
        name=payload.name.strip(),
        description=payload.description.strip(),
        monthly_price_inr=payload.monthly_price_inr,
        max_printers=payload.max_printers,
        max_employees=payload.max_employees,
        max_monthly_requests=payload.max_monthly_requests,
        features_json=payload.features_json,
        is_active=payload.is_active,
    )
    db.add(plan)
    db.commit()
    db.refresh(plan)
    return SubscriptionPlanResponse(
        id=plan.id,
        code=plan.code,
        name=plan.name,
        description=plan.description,
        monthly_price_inr=plan.monthly_price_inr,
        max_printers=plan.max_printers,
        max_employees=plan.max_employees,
        max_monthly_requests=plan.max_monthly_requests,
        features_json=plan.features_json or [],
        is_active=plan.is_active,
    )


@router.patch("/plans/{plan_id}", response_model=SubscriptionPlanResponse)
def admin_update_plan(
    plan_id: str,
    payload: SubscriptionPlanCreateRequest,
    _admin: User = Depends(require_platform_admin),
    db: Session = Depends(get_db),
):
    plan = db.get(SubscriptionPlan, plan_id)
    if plan is None:
        raise HTTPException(status_code=404, detail="Plan not found.")
    plan.name = payload.name.strip()
    plan.description = payload.description.strip()
    plan.monthly_price_inr = payload.monthly_price_inr
    plan.max_printers = payload.max_printers
    plan.max_employees = payload.max_employees
    plan.max_monthly_requests = payload.max_monthly_requests
    plan.features_json = payload.features_json
    plan.is_active = payload.is_active
    db.commit()
    db.refresh(plan)
    return SubscriptionPlanResponse(
        id=plan.id,
        code=plan.code,
        name=plan.name,
        description=plan.description,
        monthly_price_inr=plan.monthly_price_inr,
        max_printers=plan.max_printers,
        max_employees=plan.max_employees,
        max_monthly_requests=plan.max_monthly_requests,
        features_json=plan.features_json or [],
        is_active=plan.is_active,
    )


@router.get("/support", response_model=List[SupportContactResponse])
def admin_list_support_requests(
    status_filter: Optional[str] = None,
    _admin: User = Depends(require_platform_admin),
    db: Session = Depends(get_db),
):
    q = db.query(SupportRequest)
    if status_filter:
        q = q.filter(SupportRequest.status == status_filter)
    rows = q.order_by(SupportRequest.created_at.desc()).limit(200).all()
    return [
        SupportContactResponse(
            id=r.id,
            shop_id=r.shop_id,
            name=r.name,
            email=r.email,
            phone=r.phone,
            subject=r.subject,
            message=r.message,
            status=r.status,
            admin_notes=r.admin_notes,
            created_at=r.created_at,
            updated_at=r.updated_at,
        )
        for r in rows
    ]


@router.patch("/support/{support_id}", response_model=SupportContactResponse)
def admin_update_support_request(
    support_id: str,
    payload: SupportContactUpdateRequest,
    _admin: User = Depends(require_platform_admin),
    db: Session = Depends(get_db),
):
    row = db.get(SupportRequest, support_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Support request not found.")
    if payload.status is not None:
        row.status = payload.status
    if payload.admin_notes is not None:
        row.admin_notes = payload.admin_notes
    db.commit()
    db.refresh(row)
    return SupportContactResponse(
        id=row.id,
        shop_id=row.shop_id,
        name=row.name,
        email=row.email,
        phone=row.phone,
        subject=row.subject,
        message=row.message,
        status=row.status,
        admin_notes=row.admin_notes,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )
