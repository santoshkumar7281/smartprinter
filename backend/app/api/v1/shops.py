from typing import List

from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import ShopContext, get_shop_context, require_shop_roles
from app.core.config import get_settings
from app.core.security import hash_password, validate_password_strength
from app.db.base import utcnow
from app.db.session import get_db
from app.models.billing import PricingRule
from app.models.printer import Printer
from app.models.shop import Shop, ShopEmployee, ShopSetting
from app.models.system import AuditLog, Notification
from app.models.user import User
from app.schemas.admin import AuditLogResponse, NotificationResponse
from app.schemas.auth import EmployeeCreateRequest, EmployeeResponse, EmployeeUpdateRequest
from app.schemas.shop import (
    OnboardingStepUpdateRequest,
    PricingRuleCreateRequest,
    PricingRuleResponse,
    PrinterResponse,
    PrinterSyncRequest,
    PrinterUpsertRequest,
    ShopDetailResponse,
    ShopSettingsResponse,
    ShopSettingsUpdateRequest,
    ShopUpdateRequest,
)
from app.services.audit import record_audit_log
from app.services.billing import is_desktop_online
from app.services.documents import ALLOWED_EXTENSIONS, detect_and_validate_magic_bytes
from app.services.qr import (
    build_customer_upload_url,
    generate_qr_png_bytes,
    generate_qr_poster_pdf_bytes,
)
from app.storage.service import get_storage_backend

router = APIRouter(prefix="/shops", tags=["Shop Management"])


def _serialize_printer(p: Printer) -> PrinterResponse:
    return PrinterResponse(
        id=p.id,
        shop_id=p.shop_id,
        name=p.name,
        system_name=p.system_name,
        driver_name=p.driver_name,
        port_name=p.port_name,
        is_default=p.is_default,
        is_online=p.is_online,
        status_text=p.status_text,
        supports_color=p.supports_color,
        supports_duplex=p.supports_duplex,
        supported_paper_sizes=p.supported_paper_sizes or ["A4"],
        default_paper_size=p.default_paper_size,
        max_copies=p.max_copies,
        capabilities_json=p.capabilities_json or {},
        last_heartbeat_at=p.last_heartbeat_at,
    )


def _serialize_settings(s: ShopSetting) -> ShopSettingsResponse:
    return ShopSettingsResponse(
        bw_price_per_page=s.bw_price_per_page,
        color_price_per_page=s.color_price_per_page,
        duplex_discount_percent=s.duplex_discount_percent,
        a3_multiplier=s.a3_multiplier,
        currency=s.currency,
        accepted_file_types=s.accepted_file_types,
        supported_paper_sizes=s.supported_paper_sizes,
        max_upload_size_mb=s.max_upload_size_mb,
        max_files_per_request=s.max_files_per_request,
        operating_hours=s.operating_hours,
        printing_instructions=s.printing_instructions,
        delete_after_print=s.delete_after_print,
        retention_hours=s.retention_hours,
        notify_sound_enabled=s.notify_sound_enabled,
        require_approval=s.require_approval,
    )


def _serialize_shop(db: Session, shop: Shop) -> ShopDetailResponse:
    settings_row = shop.settings or db.query(ShopSetting).filter(ShopSetting.shop_id == shop.id).first()
    if settings_row is None:
        settings_row = ShopSetting(shop_id=shop.id)
        db.add(settings_row)
        db.commit()
        db.refresh(settings_row)

    printers = (
        db.query(Printer)
        .filter(Printer.shop_id == shop.id)
        .order_by(Printer.is_default.desc(), Printer.name.asc())
        .all()
    )
    app_settings = get_settings()
    logo_url = (
        f"{app_settings.backend_public_url.rstrip('/')}{app_settings.api_v1_prefix}/public/shops/{shop.slug}/logo"
        if shop.logo_storage_key
        else None
    )
    return ShopDetailResponse(
        id=shop.id,
        slug=shop.slug,
        name=shop.name,
        owner_name=shop.owner_name,
        business_email=shop.business_email,
        mobile_number=shop.mobile_number,
        address=shop.address,
        city=shop.city,
        state=shop.state,
        pincode=shop.pincode,
        has_logo=bool(shop.logo_storage_key),
        logo_url=logo_url,
        is_active=shop.is_active,
        is_accepting_requests=shop.is_accepting_requests,
        status=shop.status,
        onboarding_step=shop.onboarding_step,
        onboarding_completed=shop.onboarding_completed,
        subscription_status=shop.subscription_status,
        desktop_online=is_desktop_online(shop),
        desktop_last_seen_at=shop.desktop_last_seen_at,
        customer_upload_url=build_customer_upload_url(shop.slug),
        settings=_serialize_settings(settings_row),
        printers=[_serialize_printer(p) for p in printers],
        created_at=shop.created_at,
    )


@router.get("/{shop_id}", response_model=ShopDetailResponse)
def get_shop(ctx: ShopContext = Depends(get_shop_context), db: Session = Depends(get_db)):
    return _serialize_shop(db, ctx.shop)


@router.patch("/{shop_id}", response_model=ShopDetailResponse)
def update_shop(
    payload: ShopUpdateRequest,
    request: Request,
    ctx: ShopContext = Depends(require_shop_roles(["owner", "manager"])),
    db: Session = Depends(get_db),
):
    data = payload.model_dump(exclude_unset=True)
    for field, value in data.items():
        setattr(ctx.shop, field, value)
    record_audit_log(
        db,
        shop_id=ctx.shop.id,
        actor_user_id=ctx.user.id,
        action="shop.updated",
        resource_type="shop",
        resource_id=ctx.shop.id,
        metadata={"fields": list(data.keys())},
        request=request,
    )
    db.commit()
    db.refresh(ctx.shop)
    return _serialize_shop(db, ctx.shop)


@router.post("/{shop_id}/logo", response_model=ShopDetailResponse)
async def upload_shop_logo(
    file: UploadFile = File(...),
    ctx: ShopContext = Depends(require_shop_roles(["owner", "manager"])),
    db: Session = Depends(get_db),
):
    raw = await file.read()
    if len(raw) == 0 or len(raw) > 2 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Logo must be between 1 byte and 2 MB.")
    ext = (file.filename or "logo.png").rsplit(".", 1)[-1].lower()
    if ext not in ("png", "jpg", "jpeg"):
        raise HTTPException(status_code=400, detail="Logo must be a PNG or JPEG image.")
    ok, msg = detect_and_validate_magic_bytes(raw, ext)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)

    storage = get_storage_backend()
    if ctx.shop.logo_storage_key:
        storage.delete(ctx.shop.logo_storage_key)
    storage_key, _, _ = storage.save_bytes(ctx.shop.id, "branding", ext, raw)
    ctx.shop.logo_storage_key = storage_key
    db.commit()
    db.refresh(ctx.shop)
    return _serialize_shop(db, ctx.shop)


@router.patch("/{shop_id}/settings", response_model=ShopSettingsResponse)
def update_shop_settings(
    payload: ShopSettingsUpdateRequest,
    request: Request,
    ctx: ShopContext = Depends(require_shop_roles(["owner", "manager"])),
    db: Session = Depends(get_db),
):
    settings_row = db.query(ShopSetting).filter(ShopSetting.shop_id == ctx.shop.id).first()
    if settings_row is None:
        settings_row = ShopSetting(shop_id=ctx.shop.id)
        db.add(settings_row)

    data = payload.model_dump(exclude_unset=True)
    if "accepted_file_types" in data:
        cleaned = [e.lower().lstrip(".") for e in data["accepted_file_types"] if e.lower().lstrip(".") in ALLOWED_EXTENSIONS]
        if not cleaned:
            raise HTTPException(status_code=400, detail="At least one valid document format must be enabled.")
        data["accepted_file_types"] = cleaned
    if "supported_paper_sizes" in data and not data["supported_paper_sizes"]:
        raise HTTPException(status_code=400, detail="At least one paper size must be selected.")

    for field, value in data.items():
        setattr(settings_row, field, value)

    if ctx.shop.onboarding_step < 5:
        ctx.shop.onboarding_step = 5

    record_audit_log(
        db,
        shop_id=ctx.shop.id,
        actor_user_id=ctx.user.id,
        action="shop.settings_updated",
        resource_type="shop_settings",
        resource_id=settings_row.id,
        metadata={"fields": list(data.keys())},
        request=request,
    )
    db.commit()
    db.refresh(settings_row)
    return _serialize_settings(settings_row)


@router.post("/{shop_id}/onboarding", response_model=ShopDetailResponse)
def update_onboarding(
    payload: OnboardingStepUpdateRequest,
    ctx: ShopContext = Depends(require_shop_roles(["owner", "manager"])),
    db: Session = Depends(get_db),
):
    ctx.shop.onboarding_step = max(ctx.shop.onboarding_step, payload.step)
    if payload.completed or payload.step >= 6:
        ctx.shop.onboarding_completed = True
        ctx.shop.onboarding_step = 6
    db.commit()
    db.refresh(ctx.shop)
    return _serialize_shop(db, ctx.shop)


@router.post("/{shop_id}/desktop-heartbeat")
def desktop_heartbeat(
    payload: PrinterSyncRequest | None = None,
    ctx: ShopContext = Depends(get_shop_context),
    db: Session = Depends(get_db),
):
    now = utcnow()
    ctx.shop.desktop_last_seen_at = now
    if payload and payload.printers:
        _upsert_printers(db, ctx.shop, payload.printers)
    db.commit()
    return {"status": "ok", "desktop_last_seen_at": now}


def _upsert_printers(db: Session, shop: Shop, items: List[PrinterUpsertRequest]) -> List[Printer]:
    now = utcnow()
    has_explicit_default = any(p.is_default for p in items)
    if has_explicit_default:
        db.query(Printer).filter(Printer.shop_id == shop.id).update({"is_default": False})

    result: List[Printer] = []
    for idx, item in enumerate(items):
        existing = (
            db.query(Printer)
            .filter(Printer.shop_id == shop.id, Printer.system_name == item.system_name)
            .first()
        )
        if existing is None:
            existing = Printer(
                shop_id=shop.id,
                name=item.name,
                system_name=item.system_name,
            )
            db.add(existing)

        existing.name = item.name
        existing.driver_name = item.driver_name
        existing.port_name = item.port_name
        existing.is_default = item.is_default or (not has_explicit_default and idx == 0)
        existing.is_online = item.is_online
        existing.status_text = item.status_text
        existing.supports_color = item.supports_color
        existing.supports_duplex = item.supports_duplex
        existing.supported_paper_sizes = item.supported_paper_sizes or ["A4"]
        existing.default_paper_size = item.default_paper_size or "A4"
        existing.max_copies = item.max_copies
        existing.capabilities_json = item.capabilities_json
        existing.last_heartbeat_at = now
        result.append(existing)

    if shop.onboarding_step < 4:
        shop.onboarding_step = 4
    db.flush()
    return result


@router.get("/{shop_id}/printers", response_model=List[PrinterResponse])
def list_printers(ctx: ShopContext = Depends(get_shop_context), db: Session = Depends(get_db)):
    rows = (
        db.query(Printer)
        .filter(Printer.shop_id == ctx.shop.id)
        .order_by(Printer.is_default.desc(), Printer.name.asc())
        .all()
    )
    return [_serialize_printer(p) for p in rows]


@router.post("/{shop_id}/printers", response_model=PrinterResponse, status_code=status.HTTP_201_CREATED)
def upsert_printer(
    payload: PrinterUpsertRequest,
    ctx: ShopContext = Depends(require_shop_roles(["owner", "manager"])),
    db: Session = Depends(get_db),
):
    rows = _upsert_printers(db, ctx.shop, [payload])
    db.commit()
    db.refresh(rows[0])
    return _serialize_printer(rows[0])


@router.post("/{shop_id}/printers/sync", response_model=List[PrinterResponse])
def sync_printers(
    payload: PrinterSyncRequest,
    ctx: ShopContext = Depends(get_shop_context),
    db: Session = Depends(get_db),
):
    ctx.shop.desktop_last_seen_at = utcnow()
    _upsert_printers(db, ctx.shop, payload.printers)
    db.commit()
    all_printers = (
        db.query(Printer)
        .filter(Printer.shop_id == ctx.shop.id)
        .order_by(Printer.is_default.desc(), Printer.name.asc())
        .all()
    )
    return [_serialize_printer(p) for p in all_printers]


@router.delete("/{shop_id}/printers/{printer_id}")
def delete_printer(
    printer_id: str,
    ctx: ShopContext = Depends(require_shop_roles(["owner", "manager"])),
    db: Session = Depends(get_db),
):
    printer = (
        db.query(Printer)
        .filter(Printer.id == printer_id, Printer.shop_id == ctx.shop.id)
        .first()
    )
    if printer is None:
        raise HTTPException(status_code=404, detail="Printer not found.")
    db.delete(printer)
    db.commit()
    return {"deleted": True}


# --- Pricing Rules ---


@router.get("/{shop_id}/pricing-rules", response_model=List[PricingRuleResponse])
def list_pricing_rules(ctx: ShopContext = Depends(get_shop_context), db: Session = Depends(get_db)):
    rules = (
        db.query(PricingRule)
        .filter(PricingRule.shop_id == ctx.shop.id)
        .order_by(PricingRule.created_at.desc())
        .all()
    )
    return [
        PricingRuleResponse(
            id=r.id,
            shop_id=r.shop_id,
            name=r.name,
            paper_size=r.paper_size,
            color_mode=r.color_mode,
            sides=r.sides,
            min_pages=r.min_pages,
            max_pages=r.max_pages,
            price_per_page=r.price_per_page,
            is_active=r.is_active,
        )
        for r in rules
    ]


@router.post("/{shop_id}/pricing-rules", response_model=PricingRuleResponse, status_code=201)
def create_pricing_rule(
    payload: PricingRuleCreateRequest,
    ctx: ShopContext = Depends(require_shop_roles(["owner", "manager"])),
    db: Session = Depends(get_db),
):
    if payload.max_pages is not None and payload.max_pages < payload.min_pages:
        raise HTTPException(status_code=400, detail="max_pages must be >= min_pages.")
    rule = PricingRule(
        shop_id=ctx.shop.id,
        name=payload.name.strip(),
        paper_size=payload.paper_size.upper(),
        color_mode=payload.color_mode.lower(),
        sides=payload.sides.lower(),
        min_pages=payload.min_pages,
        max_pages=payload.max_pages,
        price_per_page=payload.price_per_page,
        is_active=payload.is_active,
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return PricingRuleResponse(
        id=rule.id,
        shop_id=rule.shop_id,
        name=rule.name,
        paper_size=rule.paper_size,
        color_mode=rule.color_mode,
        sides=rule.sides,
        min_pages=rule.min_pages,
        max_pages=rule.max_pages,
        price_per_page=rule.price_per_page,
        is_active=rule.is_active,
    )


@router.delete("/{shop_id}/pricing-rules/{rule_id}")
def delete_pricing_rule(
    rule_id: str,
    ctx: ShopContext = Depends(require_shop_roles(["owner", "manager"])),
    db: Session = Depends(get_db),
):
    rule = (
        db.query(PricingRule)
        .filter(PricingRule.id == rule_id, PricingRule.shop_id == ctx.shop.id)
        .first()
    )
    if rule is None:
        raise HTTPException(status_code=404, detail="Pricing rule not found.")
    db.delete(rule)
    db.commit()
    return {"deleted": True}


# --- Employees & RBAC ---


@router.get("/{shop_id}/employees", response_model=List[EmployeeResponse])
def list_employees(
    ctx: ShopContext = Depends(require_shop_roles(["owner", "manager"])),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(ShopEmployee, User)
        .join(User, User.id == ShopEmployee.user_id)
        .filter(ShopEmployee.shop_id == ctx.shop.id)
        .order_by(ShopEmployee.created_at.asc())
        .all()
    )
    return [
        EmployeeResponse(
            id=emp.id,
            user_id=user.id,
            shop_id=emp.shop_id,
            email=user.email,
            full_name=user.full_name,
            phone=user.phone,
            role=emp.role,
            is_active=emp.is_active,
            created_at=emp.created_at,
        )
        for emp, user in rows
    ]


@router.post("/{shop_id}/employees", response_model=EmployeeResponse, status_code=201)
def create_employee(
    payload: EmployeeCreateRequest,
    request: Request,
    ctx: ShopContext = Depends(require_shop_roles(["owner"])),
    db: Session = Depends(get_db),
):
    err = validate_password_strength(payload.password)
    if err:
        raise HTTPException(status_code=400, detail=err)

    email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == email).first()
    if user is None:
        user = User(
            email=email,
            full_name=payload.full_name.strip(),
            phone=payload.phone,
            password_hash=hash_password(payload.password),
            is_active=True,
            is_email_verified=True,
        )
        db.add(user)
        db.flush()

    existing_emp = (
        db.query(ShopEmployee)
        .filter(ShopEmployee.shop_id == ctx.shop.id, ShopEmployee.user_id == user.id)
        .first()
    )
    if existing_emp is not None:
        raise HTTPException(status_code=409, detail="This user is already an employee of your shop.")

    emp = ShopEmployee(
        shop_id=ctx.shop.id,
        user_id=user.id,
        role=payload.role,
        is_active=True,
        invited_by=ctx.user.id,
    )
    db.add(emp)
    record_audit_log(
        db,
        shop_id=ctx.shop.id,
        actor_user_id=ctx.user.id,
        action="employee.created",
        resource_type="shop_employee",
        resource_id=emp.id,
        metadata={"email": email, "role": payload.role},
        request=request,
    )
    db.commit()
    db.refresh(emp)
    return EmployeeResponse(
        id=emp.id,
        user_id=user.id,
        shop_id=emp.shop_id,
        email=user.email,
        full_name=user.full_name,
        phone=user.phone,
        role=emp.role,
        is_active=emp.is_active,
        created_at=emp.created_at,
    )


@router.patch("/{shop_id}/employees/{employee_id}", response_model=EmployeeResponse)
def update_employee(
    employee_id: str,
    payload: EmployeeUpdateRequest,
    ctx: ShopContext = Depends(require_shop_roles(["owner"])),
    db: Session = Depends(get_db),
):
    emp = (
        db.query(ShopEmployee)
        .filter(ShopEmployee.id == employee_id, ShopEmployee.shop_id == ctx.shop.id)
        .first()
    )
    if emp is None:
        raise HTTPException(status_code=404, detail="Employee not found.")
    if emp.role == "owner":
        raise HTTPException(status_code=400, detail="Shop owner membership cannot be modified here.")
    if payload.role is not None:
        emp.role = payload.role
    if payload.is_active is not None:
        emp.is_active = payload.is_active
    db.commit()
    user = db.get(User, emp.user_id)
    return EmployeeResponse(
        id=emp.id,
        user_id=emp.user_id,
        shop_id=emp.shop_id,
        email=user.email if user else "",
        full_name=user.full_name if user else "",
        phone=user.phone if user else None,
        role=emp.role,
        is_active=emp.is_active,
        created_at=emp.created_at,
    )


@router.delete("/{shop_id}/employees/{employee_id}")
def remove_employee(
    employee_id: str,
    ctx: ShopContext = Depends(require_shop_roles(["owner"])),
    db: Session = Depends(get_db),
):
    emp = (
        db.query(ShopEmployee)
        .filter(ShopEmployee.id == employee_id, ShopEmployee.shop_id == ctx.shop.id)
        .first()
    )
    if emp is None:
        raise HTTPException(status_code=404, detail="Employee not found.")
    if emp.role == "owner":
        raise HTTPException(status_code=400, detail="Cannot remove the shop owner.")
    db.delete(emp)
    db.commit()
    return {"deleted": True}


# --- QR Code & Counter Poster Downloads ---


@router.get("/{shop_id}/qr/png")
def download_qr_png(ctx: ShopContext = Depends(get_shop_context)):
    upload_url = build_customer_upload_url(ctx.shop.slug)
    png_bytes = generate_qr_png_bytes(upload_url)
    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={"Content-Disposition": f'inline; filename="{ctx.shop.slug}-qr.png"'},
    )


@router.get("/{shop_id}/qr/poster.pdf")
def download_qr_poster_pdf(ctx: ShopContext = Depends(get_shop_context)):
    pdf_bytes = generate_qr_poster_pdf_bytes(ctx.shop)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{ctx.shop.slug}-qr-poster.pdf"'},
    )


# --- Notifications & Audit Logs ---


@router.get("/{shop_id}/notifications", response_model=List[NotificationResponse])
def list_notifications(
    unread_only: bool = False,
    limit: int = 50,
    ctx: ShopContext = Depends(get_shop_context),
    db: Session = Depends(get_db),
):
    q = db.query(Notification).filter(Notification.shop_id == ctx.shop.id)
    if unread_only:
        q = q.filter(Notification.is_read.is_(False))
    rows = q.order_by(Notification.created_at.desc()).limit(min(limit, 200)).all()
    return [
        NotificationResponse(
            id=n.id,
            shop_id=n.shop_id,
            request_id=n.request_id,
            event_type=n.event_type,
            title=n.title,
            body=n.body,
            payload_json=n.payload_json or {},
            is_read=n.is_read,
            created_at=n.created_at,
        )
        for n in rows
    ]


@router.post("/{shop_id}/notifications/read-all")
def mark_notifications_read(ctx: ShopContext = Depends(get_shop_context), db: Session = Depends(get_db)):
    db.query(Notification).filter(
        Notification.shop_id == ctx.shop.id, Notification.is_read.is_(False)
    ).update({"is_read": True})
    db.commit()
    return {"ok": True}


@router.get("/{shop_id}/audit-logs", response_model=List[AuditLogResponse])
def list_audit_logs(
    limit: int = 100,
    ctx: ShopContext = Depends(require_shop_roles(["owner", "manager"])),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(AuditLog)
        .filter(AuditLog.shop_id == ctx.shop.id)
        .order_by(AuditLog.created_at.desc())
        .limit(min(limit, 300))
        .all()
    )
    return [
        AuditLogResponse(
            id=a.id,
            shop_id=a.shop_id,
            actor_user_id=a.actor_user_id,
            actor_type=a.actor_type,
            action=a.action,
            resource_type=a.resource_type,
            resource_id=a.resource_id,
            ip_address=a.ip_address,
            metadata_json=a.metadata_json or {},
            created_at=a.created_at,
        )
        for a in rows
    ]
