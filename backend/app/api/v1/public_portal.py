import json
import logging
import time
from datetime import timedelta
from threading import Lock
from typing import Dict, List, Optional, Tuple

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Request, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import generate_tracking_token
from app.db.base import utcnow
from app.db.session import get_db
from app.models.billing import Payment
from app.models.printer import Printer
from app.models.printing import (
    Customer,
    PrintDocument,
    PrintRequest,
    RequestStatus,
)
from app.models.shop import Shop, ShopSetting, SubscriptionPlan, SupportRequest
from app.models.system import Notification
from app.schemas.admin import (
    SubscriptionPlanResponse,
    SupportContactCreateRequest,
    SupportContactResponse,
)
from app.schemas.printing import (
    CustomerRequestSubmissionResponse,
    CustomerTrackingResponse,
    PriceQuoteItemResponse,
    PriceQuoteRequest,
    PriceQuoteResponse,
    PrintDocumentResponse,
    PrintJobResponse,
    PublicShopResponse,
)
from app.services.audit import record_audit_log
from app.services.billing import is_desktop_online
from app.services.documents import validate_uploaded_document
from app.services.pricing import calculate_quote
from app.services.queue_engine import (
    allocate_queue_entry_atomic,
    compute_queue_position,
    transition_request_status,
)
from app.services.realtime import realtime_hub
from app.storage.service import get_storage_backend

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/public", tags=["Customer QR Portal & Public"])

# Short-lived idempotency cache (10 min TTL) preventing duplicate print requests when mobile clients retry
_IDEMPOTENCY_LOCK = Lock()
_IDEMPOTENCY_CACHE: Dict[str, Tuple[float, str]] = {}
_IDEMPOTENCY_TTL_SECONDS = 600.0


def _lookup_idempotent_request(shop_id: str, key: Optional[str]) -> Optional[str]:
    if not key or len(key) > 128:
        return None
    now = time.monotonic()
    composite = f"{shop_id}:{key.strip()}"
    with _IDEMPOTENCY_LOCK:
        # Opportunistically prune expired entries
        if len(_IDEMPOTENCY_CACHE) > 500:
            expired = [k for k, (ts, _) in _IDEMPOTENCY_CACHE.items() if now - ts > _IDEMPOTENCY_TTL_SECONDS]
            for k in expired:
                _IDEMPOTENCY_CACHE.pop(k, None)
        entry = _IDEMPOTENCY_CACHE.get(composite)
        if entry and (now - entry[0]) <= _IDEMPOTENCY_TTL_SECONDS:
            return entry[1]
    return None


def _store_idempotent_request(shop_id: str, key: Optional[str], request_id: str) -> None:
    if not key or len(key) > 128:
        return
    composite = f"{shop_id}:{key.strip()}"
    with _IDEMPOTENCY_LOCK:
        _IDEMPOTENCY_CACHE[composite] = (time.monotonic(), request_id)


def _get_public_shop(db: Session, shop_slug: str) -> Shop:
    shop = db.query(Shop).filter(Shop.slug == shop_slug).first()
    if shop is None:
        raise HTTPException(status_code=404, detail="Shop not found.")
    return shop


def serialize_document(d: PrintDocument) -> PrintDocumentResponse:
    return PrintDocumentResponse(
        id=d.id,
        original_filename=d.original_filename,
        mime_type=d.mime_type,
        file_extension=d.file_extension,
        file_size_bytes=d.file_size_bytes,
        page_count=d.page_count,
        selected_page_count=d.selected_page_count,
        copies=d.copies,
        color_mode=d.color_mode,
        sides=d.sides,
        paper_size=d.paper_size,
        page_range=d.page_range,
        orientation=d.orientation,
        unit_price_per_page=d.unit_price_per_page,
        line_total=d.line_total,
        malware_scan_status=d.malware_scan_status,
        is_deleted=d.is_deleted,
        created_at=d.created_at,
    )


def serialize_job(j) -> PrintJobResponse:
    return PrintJobResponse(
        id=j.id,
        document_id=j.document_id,
        printer_id=j.printer_id,
        printer_system_name=j.printer_system_name,
        windows_spooler_job_id=j.windows_spooler_job_id,
        attempt_number=j.attempt_number,
        spooler_status=j.spooler_status,
        raw_spooler_state=j.raw_spooler_state,
        capability_warnings=j.capability_warnings or [],
        error_message=j.error_message,
        submitted_at=j.submitted_at,
        started_at=j.started_at,
        completed_at=j.completed_at,
    )


@router.get("/plans", response_model=List[SubscriptionPlanResponse])
def list_public_plans(db: Session = Depends(get_db)):
    plans = (
        db.query(SubscriptionPlan)
        .filter(SubscriptionPlan.is_active.is_(True))
        .order_by(SubscriptionPlan.monthly_price_inr.asc())
        .all()
    )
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


@router.get("/shops/{shop_slug}", response_model=PublicShopResponse)
def get_public_shop_portal(shop_slug: str, db: Session = Depends(get_db)):
    shop = _get_public_shop(db, shop_slug)
    settings_row = shop.settings or db.query(ShopSetting).filter(ShopSetting.shop_id == shop.id).first()
    if settings_row is None:
        raise HTTPException(status_code=500, detail="Shop settings missing.")

    printers = db.query(Printer).filter(Printer.shop_id == shop.id).all()
    supports_color = any(p.supports_color for p in printers) if printers else True
    supports_duplex = any(p.supports_duplex for p in printers) if printers else True

    desktop_online = is_desktop_online(shop)
    if shop.status == "suspended" or not shop.is_active:
        availability = "suspended"
    elif not shop.is_accepting_requests:
        availability = "closed"
    elif not desktop_online:
        availability = "open"  # Shop still accepts queue submissions even if desktop temporarily offline
    else:
        availability = "open"

    app_settings = get_settings()
    logo_url = (
        f"{app_settings.backend_public_url.rstrip('/')}{app_settings.api_v1_prefix}/public/shops/{shop.slug}/logo"
        if shop.logo_storage_key
        else None
    )

    return PublicShopResponse(
        id=shop.id,
        slug=shop.slug,
        name=shop.name,
        city=shop.city,
        state=shop.state,
        address=shop.address,
        has_logo=bool(shop.logo_storage_key),
        logo_url=logo_url,
        is_accepting_requests=shop.is_accepting_requests and shop.is_active and shop.status != "suspended",
        desktop_online=desktop_online,
        availability_status=availability,
        printing_instructions=settings_row.printing_instructions,
        operating_hours=settings_row.operating_hours,
        bw_price_per_page=settings_row.bw_price_per_page,
        color_price_per_page=settings_row.color_price_per_page,
        duplex_discount_percent=settings_row.duplex_discount_percent,
        a3_multiplier=settings_row.a3_multiplier,
        currency=settings_row.currency,
        accepted_file_types=settings_row.accepted_file_types,
        supported_paper_sizes=settings_row.supported_paper_sizes,
        max_upload_size_mb=settings_row.max_upload_size_mb,
        max_files_per_request=settings_row.max_files_per_request,
        supports_color=supports_color,
        supports_duplex=supports_duplex,
    )


@router.get("/shops/{shop_slug}/logo")
def get_public_shop_logo(shop_slug: str, db: Session = Depends(get_db)):
    shop = _get_public_shop(db, shop_slug)
    if not shop.logo_storage_key:
        raise HTTPException(status_code=404, detail="Shop logo not found.")
    storage = get_storage_backend()
    try:
        data = storage.read_bytes(shop.logo_storage_key)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Shop logo file missing.")
    media_type = "image/png" if data.startswith(b"\x89PNG") else "image/jpeg"
    return Response(content=data, media_type=media_type, headers={"Cache-Control": "public, max-age=3600"})


@router.post("/shops/{shop_slug}/quote", response_model=PriceQuoteResponse)
def quote_print_request(
    shop_slug: str,
    payload: PriceQuoteRequest,
    db: Session = Depends(get_db),
):
    shop = _get_public_shop(db, shop_slug)
    try:
        result = calculate_quote(db, shop, [item.model_dump() for item in payload.items])
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    return PriceQuoteResponse(
        currency=result.currency,
        total_pages=result.total_pages,
        bw_pages=result.bw_pages,
        color_pages=result.color_pages,
        total_copies=result.total_copies,
        estimated_price=result.estimated_price,
        items=[PriceQuoteItemResponse(**item.__dict__) for item in result.items],
    )


@router.post(
    "/shops/{shop_slug}/requests",
    response_model=CustomerRequestSubmissionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def submit_customer_print_request(
    shop_slug: str,
    request: Request,
    files: List[UploadFile] = File(...),
    options_json: str = Form(default="[]"),
    customer_name: Optional[str] = Form(default=None),
    customer_phone: Optional[str] = Form(default=None),
    customer_note: Optional[str] = Form(default=None),
    x_idempotency_key: Optional[str] = Header(default=None, alias="X-Idempotency-Key"),
    db: Session = Depends(get_db),
):
    shop = _get_public_shop(db, shop_slug)
    if not shop.is_active or shop.status == "suspended":
        raise HTTPException(status_code=403, detail="This shop is currently unavailable.")
    if not shop.is_accepting_requests:
        raise HTTPException(
            status_code=400,
            detail="This shop is not accepting new printing requests right now.",
        )

    # Deduplicate safe retries from flaky mobile networks
    existing_req_id = _lookup_idempotent_request(shop.id, x_idempotency_key)
    if existing_req_id:
        existing_req = (
            db.query(PrintRequest)
            .filter(PrintRequest.id == existing_req_id, PrintRequest.shop_id == shop.id)
            .first()
        )
        if existing_req is not None:
            logger.info(
                "Idempotent retry matched existing request %s for shop=%s",
                existing_req.queue_number,
                shop.slug,
            )
            currency = shop.settings.currency if shop.settings else "INR"
            app_settings = get_settings()
            return {
                "request_id": existing_req.id,
                "queue_number": existing_req.queue_number,
                "queue_position": compute_queue_position(db, shop.id, existing_req.id),
                "tracking_token": existing_req.tracking_token,
                "tracking_url": f"{app_settings.public_web_url.rstrip('/')}/track/{existing_req.tracking_token}",
                "status": existing_req.status,
                "total_pages": existing_req.total_pages,
                "bw_pages": existing_req.bw_pages,
                "color_pages": existing_req.color_pages,
                "total_copies": existing_req.total_copies,
                "estimated_price": existing_req.estimated_price,
                "currency": currency,
                "documents": [serialize_document(d) for d in existing_req.documents],
                "created_at": existing_req.created_at,
            }

    settings_row = shop.settings or db.query(ShopSetting).filter(ShopSetting.shop_id == shop.id).first()
    if settings_row is None:
        raise HTTPException(status_code=500, detail="Shop settings not configured.")

    if not files:
        raise HTTPException(status_code=400, detail="Please upload at least one document.")
    if len(files) > settings_row.max_files_per_request:
        raise HTTPException(
            status_code=400,
            detail=f"You can upload at most {settings_row.max_files_per_request} files per request.",
        )

    try:
        parsed_options = json.loads(options_json) if options_json else []
        if not isinstance(parsed_options, list):
            raise ValueError("options_json must be a JSON array.")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid printing options format: {exc}")

    # 1. Read and strictly validate all uploaded files BEFORE touching storage or DB
    validated_uploads = []
    pricing_inputs = []
    supported_papers = {p.upper() for p in (settings_row.supported_paper_sizes or ["A4"])}
    max_file_bytes = settings_row.max_upload_size_mb * 1024 * 1024
    total_upload_bytes = 0

    for idx, up_file in enumerate(files):
        raw_bytes = await up_file.read()
        total_upload_bytes += len(raw_bytes)
        if len(raw_bytes) > max_file_bytes:
            logger.warning(
                "Upload rejected (too large): shop=%s filename=%s size=%d limit=%d",
                shop.slug,
                up_file.filename,
                len(raw_bytes),
                max_file_bytes,
            )
            raise HTTPException(
                status_code=413,
                detail=f"Upload failed because '{up_file.filename or 'file'}' exceeds the maximum size limit of {settings_row.max_upload_size_mb} MB.",
            )
        try:
            validated = validate_uploaded_document(
                filename=up_file.filename or f"document_{idx + 1}.pdf",
                data=raw_bytes,
                allowed_extensions=settings_row.accepted_file_types,
                max_size_mb=settings_row.max_upload_size_mb,
            )
        except ValueError as exc:
            logger.warning(
                "Upload validation failed: shop=%s filename=%s reason=%s",
                shop.slug,
                up_file.filename,
                exc,
            )
            raise HTTPException(status_code=400, detail=str(exc))

        opt = parsed_options[idx] if idx < len(parsed_options) and isinstance(parsed_options[idx], dict) else {}
        copies = int(opt.get("copies", 1))
        if copies < 1 or copies > 500:
            raise HTTPException(status_code=400, detail="Copies must be between 1 and 500.")

        color_mode = str(opt.get("color_mode", "bw")).lower()
        if color_mode not in ("bw", "color"):
            raise HTTPException(status_code=400, detail="color_mode must be 'bw' or 'color'.")

        sides = str(opt.get("sides", "single")).lower()
        if sides not in ("single", "double"):
            raise HTTPException(status_code=400, detail="sides must be 'single' or 'double'.")

        paper_size = str(opt.get("paper_size", "A4")).upper()
        if paper_size not in supported_papers:
            raise HTTPException(
                status_code=400,
                detail=f"Paper size '{paper_size}' is not enabled at this shop. Supported: {', '.join(sorted(supported_papers))}.",
            )

        orientation = str(opt.get("orientation", "portrait")).lower()
        if orientation not in ("portrait", "landscape"):
            raise HTTPException(status_code=400, detail="orientation must be 'portrait' or 'landscape'.")

        page_range = str(opt.get("page_range", "all")).strip() or "all"

        validated_uploads.append((validated, raw_bytes))
        pricing_inputs.append(
            {
                "filename": validated.original_filename,
                "page_count": validated.page_count,
                "copies": copies,
                "color_mode": color_mode,
                "sides": sides,
                "paper_size": paper_size,
                "page_range": page_range,
                "orientation": orientation,
            }
        )

    # 2. Calculate authoritative pricing & validate page ranges
    try:
        quote = calculate_quote(db, shop, pricing_inputs)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    # 3. Encrypt and persist files to private storage (cleanup on failure)
    storage = get_storage_backend()
    saved_keys: List[str] = []
    stored_meta = []
    try:
        for (validated, raw_bytes), priced in zip(validated_uploads, quote.items):
            storage_key, stored_filename, sha256_hex = storage.save_bytes(
                shop.id, "documents", validated.extension, raw_bytes
            )
            saved_keys.append(storage_key)
            stored_meta.append((validated, priced, storage_key, stored_filename, sha256_hex))
    except Exception:
        for k in saved_keys:
            storage.delete(k)
        raise

    # 4. Atomic DB transaction: customer + PrintRequest + QueueEntry + PrintDocuments + Payment + Notification
    try:
        customer = None
        if customer_name or customer_phone:
            customer = Customer(
                shop_id=shop.id,
                name=customer_name.strip()[:150] if customer_name else None,
                phone=customer_phone.strip()[:32] if customer_phone else None,
            )
            db.add(customer)
            db.flush()

        default_printer = (
            db.query(Printer)
            .filter(Printer.shop_id == shop.id, Printer.is_default.is_(True))
            .first()
        )

        tracking_token = generate_tracking_token()
        retention_hours = max(1, settings_row.retention_hours)

        req_obj = PrintRequest(
            shop_id=shop.id,
            customer_id=customer.id if customer else None,
            printer_id=default_printer.id if default_printer else None,
            queue_number="PENDING",
            tracking_token=tracking_token,
            status=RequestStatus.WAITING_APPROVAL,
            customer_note=customer_note.strip()[:1000] if customer_note else None,
            total_pages=quote.total_pages,
            bw_pages=quote.bw_pages,
            color_pages=quote.color_pages,
            total_copies=quote.total_copies,
            estimated_price=quote.estimated_price,
            retention_expires_at=utcnow() + timedelta(hours=retention_hours),
        )
        queue_entry = allocate_queue_entry_atomic(db, shop_id=shop.id, request_obj=req_obj)

        for validated, priced, storage_key, stored_filename, sha256_hex in stored_meta:
            db.add(
                PrintDocument(
                    request_id=req_obj.id,
                    shop_id=shop.id,
                    original_filename=validated.original_filename,
                    stored_filename=stored_filename,
                    storage_key=storage_key,
                    mime_type=validated.mime_type,
                    file_extension=validated.extension,
                    file_size_bytes=validated.file_size_bytes,
                    sha256_hash=sha256_hex,
                    page_count=validated.page_count,
                    selected_page_count=priced.selected_page_count,
                    copies=priced.copies,
                    color_mode=priced.color_mode,
                    sides=priced.sides,
                    paper_size=priced.paper_size,
                    page_range=priced.page_range,
                    orientation=priced.orientation,
                    unit_price_per_page=priced.unit_price_per_page,
                    line_total=priced.line_total,
                    malware_scan_status=validated.malware_scan_status,
                )
            )

        db.add(
            Payment(
                shop_id=shop.id,
                request_id=req_obj.id,
                amount=quote.estimated_price,
                currency=quote.currency,
                method="unpaid",
                status="pending",
            )
        )

        first_doc_name = stored_meta[0][0].original_filename
        extra_docs = len(stored_meta) - 1
        doc_summary = f"{first_doc_name} (+{extra_docs} more)" if extra_docs > 0 else first_doc_name
        color_summary = "Colour" if quote.color_pages > 0 and quote.bw_pages == 0 else (
            "Mixed B&W/Colour" if quote.color_pages > 0 else "B&W"
        )

        notif_payload = {
            "request_id": req_obj.id,
            "queue_number": req_obj.queue_number,
            "document_name": doc_summary,
            "document_count": len(stored_meta),
            "total_pages": quote.total_pages,
            "total_copies": quote.total_copies,
            "color_mode": color_summary,
            "estimated_price": str(quote.estimated_price),
            "currency": quote.currency,
            "customer_name": customer.name if customer else None,
            "status": req_obj.status,
        }
        db.add(
            Notification(
                shop_id=shop.id,
                request_id=req_obj.id,
                event_type="request.created",
                title=f"New Print Request {req_obj.queue_number}",
                body=f"{doc_summary} • {quote.total_pages} pages ({color_summary}) • {quote.currency} {quote.estimated_price:.2f}",
                payload_json=notif_payload,
            )
        )
        record_audit_log(
            db,
            shop_id=shop.id,
            actor_type="customer",
            action="print_request.submitted",
            resource_type="print_request",
            resource_id=req_obj.id,
            metadata={"queue_number": req_obj.queue_number, "files": len(stored_meta)},
            request=request,
        )
        db.commit()
        db.refresh(req_obj)
        _store_idempotent_request(shop.id, x_idempotency_key, req_obj.id)
        logger.info(
            "Print request created: shop=%s queue=%s files=%d total_bytes=%d price=%s %s",
            shop.slug,
            req_obj.queue_number,
            len(stored_meta),
            total_upload_bytes,
            quote.currency,
            quote.estimated_price,
        )
    except Exception:
        db.rollback()
        for k in saved_keys:
            storage.delete(k)
        raise

    # 5. Push real-time WebSocket event to shop desktop & web dashboards
    await realtime_hub.broadcast_to_shop(
        shop.id,
        {
            "event": "request.created",
            "data": notif_payload,
        },
    )

    queue_pos = compute_queue_position(db, shop.id, req_obj.id)
    app_settings = get_settings()
    tracking_url = f"{app_settings.public_web_url.rstrip('/')}/track/{req_obj.tracking_token}"

    return {
        "request_id": req_obj.id,
        "queue_number": req_obj.queue_number,
        "queue_position": queue_pos,
        "tracking_token": req_obj.tracking_token,
        "tracking_url": tracking_url,
        "status": req_obj.status,
        "total_pages": req_obj.total_pages,
        "bw_pages": req_obj.bw_pages,
        "color_pages": req_obj.color_pages,
        "total_copies": req_obj.total_copies,
        "estimated_price": req_obj.estimated_price,
        "currency": quote.currency,
        "documents": [serialize_document(d) for d in req_obj.documents],
        "created_at": req_obj.created_at,
    }


@router.get("/track/{tracking_token}", response_model=CustomerTrackingResponse)
def track_customer_request(tracking_token: str, db: Session = Depends(get_db)):
    req_obj = db.query(PrintRequest).filter(PrintRequest.tracking_token == tracking_token).first()
    if req_obj is None:
        raise HTTPException(status_code=404, detail="Print request not found. Check your tracking link.")

    shop = db.get(Shop, req_obj.shop_id)
    currency = shop.settings.currency if (shop and shop.settings) else "INR"
    pos = compute_queue_position(db, req_obj.shop_id, req_obj.id)
    can_cancel = req_obj.status in (RequestStatus.UPLOADED, RequestStatus.WAITING_APPROVAL)

    return CustomerTrackingResponse(
        queue_number=req_obj.queue_number,
        queue_position=pos,
        shop_name=shop.name if shop else "SmartPrinter Shop",
        shop_slug=shop.slug if shop else "",
        status=req_obj.status,
        rejection_reason=req_obj.rejection_reason,
        total_pages=req_obj.total_pages,
        bw_pages=req_obj.bw_pages,
        color_pages=req_obj.color_pages,
        total_copies=req_obj.total_copies,
        estimated_price=req_obj.estimated_price,
        final_price=req_obj.final_price,
        currency=currency,
        can_cancel=can_cancel,
        documents=[serialize_document(d) for d in req_obj.documents],
        jobs=[serialize_job(j) for j in req_obj.jobs],
        created_at=req_obj.created_at,
        updated_at=req_obj.updated_at,
        completed_at=req_obj.completed_at,
    )


@router.post("/track/{tracking_token}/cancel", response_model=CustomerTrackingResponse)
async def cancel_by_customer(
    tracking_token: str,
    request: Request,
    db: Session = Depends(get_db),
):
    req_obj = db.query(PrintRequest).filter(PrintRequest.tracking_token == tracking_token).first()
    if req_obj is None:
        raise HTTPException(status_code=404, detail="Print request not found.")
    if req_obj.status not in (RequestStatus.UPLOADED, RequestStatus.WAITING_APPROVAL):
        raise HTTPException(
            status_code=400,
            detail=f"Cannot cancel request once it is '{req_obj.status}'. Please speak with the shop operator.",
        )

    req_obj = transition_request_status(
        db,
        shop_id=req_obj.shop_id,
        request_id=req_obj.id,
        new_status=RequestStatus.CANCELLED,
    )
    record_audit_log(
        db,
        shop_id=req_obj.shop_id,
        actor_type="customer",
        action="print_request.cancelled_by_customer",
        resource_type="print_request",
        resource_id=req_obj.id,
        metadata={"queue_number": req_obj.queue_number},
        request=request,
    )
    db.commit()
    db.refresh(req_obj)

    event = {
        "event": "request.updated",
        "data": {
            "request_id": req_obj.id,
            "queue_number": req_obj.queue_number,
            "status": req_obj.status,
        },
    }
    await realtime_hub.broadcast_to_shop(req_obj.shop_id, event)
    await realtime_hub.broadcast_to_tracker(req_obj.tracking_token, event)
    return track_customer_request(tracking_token, db)


@router.post("/support/contact", response_model=SupportContactResponse, status_code=201)
def create_support_contact(
    payload: SupportContactCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    row = SupportRequest(
        shop_id=payload.shop_id,
        name=payload.name.strip(),
        email=payload.email.strip().lower(),
        phone=payload.phone.strip() if payload.phone else None,
        subject=payload.subject.strip(),
        message=payload.message.strip(),
        status="open",
    )
    db.add(row)
    record_audit_log(
        db,
        shop_id=payload.shop_id,
        actor_type="customer",
        action="support.submitted",
        resource_type="support_request",
        resource_id=row.id,
        metadata={"email": row.email, "subject": row.subject},
        request=request,
    )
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
