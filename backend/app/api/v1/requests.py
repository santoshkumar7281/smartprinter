from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import asc, desc
from sqlalchemy.orm import Session

from app.api.deps import ShopContext, get_shop_context
from app.api.v1.public_portal import serialize_document, serialize_job
from app.db.base import utcnow
from app.db.session import get_db
from app.models.billing import Payment
from app.models.printer import Printer
from app.models.printing import (
    PrintDocument,
    PrintJob,
    PrintRequest,
    QueueEntry,
    RequestStatus,
    SpoolerStatus,
)
from app.schemas.billing import PaymentResponse, RecordPaymentRequest
from app.schemas.printing import (
    ApproveRequestInput,
    PrintJobCreateInput,
    PrintJobResponse,
    PrintJobUpdateInput,
    PrintRequestResponse,
    RejectRequestInput,
)
from app.services.audit import record_audit_log
from app.services.queue_engine import (
    approve_and_lock_request,
    compute_queue_position,
    transition_request_status,
)
from app.services.realtime import realtime_hub
from app.services.retention import purge_request_documents
from app.storage.service import get_storage_backend

router = APIRouter(prefix="/shops/{shop_id}/requests", tags=["Queue & Print Requests"])


def serialize_request(db: Session, req: PrintRequest, currency: str = "INR") -> PrintRequestResponse:
    pay_status = req.payments[-1].status if req.payments else "pending"
    pos = compute_queue_position(db, req.shop_id, req.id)
    return PrintRequestResponse(
        id=req.id,
        shop_id=req.shop_id,
        queue_number=req.queue_number,
        queue_position=pos,
        tracking_token=req.tracking_token,
        status=req.status,
        customer_name=req.customer.name if req.customer else None,
        customer_phone=req.customer.phone if req.customer else None,
        customer_note=req.customer_note,
        rejection_reason=req.rejection_reason,
        printer_id=req.printer_id,
        total_pages=req.total_pages,
        bw_pages=req.bw_pages,
        color_pages=req.color_pages,
        total_copies=req.total_copies,
        estimated_price=req.estimated_price,
        final_price=req.final_price,
        currency=currency,
        payment_status=pay_status,
        documents_purged=req.documents_purged,
        retention_expires_at=req.retention_expires_at,
        version=req.version,
        documents=[serialize_document(d) for d in req.documents],
        jobs=[serialize_job(j) for j in req.jobs],
        created_at=req.created_at,
        updated_at=req.updated_at,
        completed_at=req.completed_at,
    )


async def _broadcast_request_state(req: PrintRequest, event_name: str = "request.updated") -> None:
    payload = {
        "event": event_name,
        "data": {
            "request_id": req.id,
            "queue_number": req.queue_number,
            "status": req.status,
            "rejection_reason": req.rejection_reason,
            "estimated_price": str(req.estimated_price),
            "final_price": str(req.final_price) if req.final_price is not None else None,
            "version": req.version,
        },
    }
    await realtime_hub.broadcast_to_shop(req.shop_id, payload)
    await realtime_hub.broadcast_to_tracker(req.tracking_token, payload)


@router.get("", response_model=List[PrintRequestResponse])
def list_requests(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    active_only: bool = False,
    search: Optional[str] = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    ctx: ShopContext = Depends(get_shop_context),
    db: Session = Depends(get_db),
):
    q = (
        db.query(PrintRequest)
        .outerjoin(QueueEntry, QueueEntry.request_id == PrintRequest.id)
        .filter(PrintRequest.shop_id == ctx.shop.id)
    )
    if active_only:
        q = q.filter(PrintRequest.status.in_(list(RequestStatus.ACTIVE | {RequestStatus.FAILED})))
    elif status_filter:
        statuses = [s.strip().upper() for s in status_filter.split(",") if s.strip()]
        q = q.filter(PrintRequest.status.in_(statuses))

    if search:
        term = f"%{search.strip()}%"
        q = q.filter(PrintRequest.queue_number.ilike(term))

    if active_only:
        # FIFO ordering for active queue
        q = q.order_by(desc(QueueEntry.priority), asc(QueueEntry.sequence_number), asc(PrintRequest.created_at))
    else:
        q = q.order_by(desc(PrintRequest.created_at))

    rows = q.offset(offset).limit(limit).all()
    currency = ctx.shop.settings.currency if ctx.shop.settings else "INR"
    return [serialize_request(db, r, currency=currency) for r in rows]


@router.get("/{request_id}", response_model=PrintRequestResponse)
def get_request_detail(
    request_id: str,
    ctx: ShopContext = Depends(get_shop_context),
    db: Session = Depends(get_db),
):
    req = (
        db.query(PrintRequest)
        .filter(PrintRequest.id == request_id, PrintRequest.shop_id == ctx.shop.id)
        .first()
    )
    if req is None:
        raise HTTPException(status_code=404, detail="Print request not found.")
    currency = ctx.shop.settings.currency if ctx.shop.settings else "INR"
    return serialize_request(db, req, currency=currency)


@router.get("/{request_id}/documents/{document_id}/download")
def download_request_document(
    request_id: str,
    document_id: str,
    request: Request,
    ctx: ShopContext = Depends(get_shop_context),
    db: Session = Depends(get_db),
):
    """
    Strictly tenant-isolated authenticated document download for desktop preview & printing.
    Never exposes documents via unauthenticated/public URLs.
    """
    doc = (
        db.query(PrintDocument)
        .filter(
            PrintDocument.id == document_id,
            PrintDocument.request_id == request_id,
            PrintDocument.shop_id == ctx.shop.id,
        )
        .first()
    )
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    if doc.is_deleted:
        raise HTTPException(
            status_code=410,
            detail="Document has been purged according to the shop's privacy retention policy.",
        )

    storage = get_storage_backend()
    try:
        raw_bytes = storage.read_bytes(doc.storage_key)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Document file is no longer available in storage.")

    record_audit_log(
        db,
        shop_id=ctx.shop.id,
        actor_user_id=ctx.user.id,
        action="document.downloaded",
        resource_type="print_document",
        resource_id=doc.id,
        metadata={"request_id": request_id, "filename": doc.original_filename},
        request=request,
    )
    db.commit()

    return Response(
        content=raw_bytes,
        media_type=doc.mime_type,
        headers={
            "Content-Disposition": f'inline; filename="{doc.original_filename}"',
            "Cache-Control": "no-store, no-cache, must-revalidate",
            "Pragma": "no-cache",
            "X-Document-SHA256": doc.sha256_hash,
        },
    )


@router.post("/{request_id}/approve", response_model=PrintRequestResponse)
async def approve_request(
    request_id: str,
    payload: ApproveRequestInput | None = None,
    request: Request = None,
    ctx: ShopContext = Depends(get_shop_context),
    db: Session = Depends(get_db),
):
    printer_id = payload.printer_id if payload else None
    if printer_id:
        p = db.query(Printer).filter(Printer.id == printer_id, Printer.shop_id == ctx.shop.id).first()
        if p is None:
            raise HTTPException(status_code=404, detail="Selected printer not found in this shop.")

    try:
        req, changed = approve_and_lock_request(
            db,
            shop_id=ctx.shop.id,
            request_id=request_id,
            user_id=ctx.user.id,
            printer_id=printer_id,
            expected_version=payload.expected_version if payload else None,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except PermissionError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if changed:
        record_audit_log(
            db,
            shop_id=ctx.shop.id,
            actor_user_id=ctx.user.id,
            action="print_request.approved",
            resource_type="print_request",
            resource_id=req.id,
            metadata={"queue_number": req.queue_number, "printer_id": req.printer_id},
            request=request,
        )
    db.commit()
    db.refresh(req)
    await _broadcast_request_state(req, "request.approved")
    currency = ctx.shop.settings.currency if ctx.shop.settings else "INR"
    return serialize_request(db, req, currency=currency)


@router.post("/{request_id}/reject", response_model=PrintRequestResponse)
async def reject_request(
    request_id: str,
    payload: RejectRequestInput,
    request: Request,
    ctx: ShopContext = Depends(get_shop_context),
    db: Session = Depends(get_db),
):
    try:
        req = transition_request_status(
            db,
            shop_id=ctx.shop.id,
            request_id=request_id,
            new_status=RequestStatus.REJECTED,
            user_id=ctx.user.id,
            rejection_reason=payload.reason.strip(),
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    record_audit_log(
        db,
        shop_id=ctx.shop.id,
        actor_user_id=ctx.user.id,
        action="print_request.rejected",
        resource_type="print_request",
        resource_id=req.id,
        metadata={"queue_number": req.queue_number, "reason": payload.reason.strip()},
        request=request,
    )
    db.commit()
    db.refresh(req)
    await _broadcast_request_state(req, "request.rejected")
    currency = ctx.shop.settings.currency if ctx.shop.settings else "INR"
    return serialize_request(db, req, currency=currency)


@router.post("/{request_id}/cancel", response_model=PrintRequestResponse)
async def cancel_request_by_shop(
    request_id: str,
    request: Request,
    ctx: ShopContext = Depends(get_shop_context),
    db: Session = Depends(get_db),
):
    try:
        req = transition_request_status(
            db,
            shop_id=ctx.shop.id,
            request_id=request_id,
            new_status=RequestStatus.CANCELLED,
            user_id=ctx.user.id,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    record_audit_log(
        db,
        shop_id=ctx.shop.id,
        actor_user_id=ctx.user.id,
        action="print_request.cancelled",
        resource_type="print_request",
        resource_id=req.id,
        metadata={"queue_number": req.queue_number},
        request=request,
    )
    db.commit()
    db.refresh(req)
    await _broadcast_request_state(req, "request.cancelled")
    currency = ctx.shop.settings.currency if ctx.shop.settings else "INR"
    return serialize_request(db, req, currency=currency)


@router.post("/{request_id}/retry", response_model=PrintRequestResponse)
async def retry_failed_request(
    request_id: str,
    request: Request,
    ctx: ShopContext = Depends(get_shop_context),
    db: Session = Depends(get_db),
):
    req = (
        db.query(PrintRequest)
        .filter(PrintRequest.id == request_id, PrintRequest.shop_id == ctx.shop.id)
        .first()
    )
    if req is None:
        raise HTTPException(status_code=404, detail="Print request not found.")
    if req.status != RequestStatus.FAILED:
        raise HTTPException(status_code=400, detail="Only FAILED requests can be retried.")
    if req.documents_purged:
        raise HTTPException(
            status_code=410,
            detail="Documents have already been purged; cannot retry this request.",
        )

    req = transition_request_status(
        db,
        shop_id=ctx.shop.id,
        request_id=request_id,
        new_status=RequestStatus.WAITING_APPROVAL,
        user_id=ctx.user.id,
    )
    record_audit_log(
        db,
        shop_id=ctx.shop.id,
        actor_user_id=ctx.user.id,
        action="print_request.retried",
        resource_type="print_request",
        resource_id=req.id,
        metadata={"queue_number": req.queue_number},
        request=request,
    )
    db.commit()
    db.refresh(req)
    await _broadcast_request_state(req, "request.retried")
    currency = ctx.shop.settings.currency if ctx.shop.settings else "INR"
    return serialize_request(db, req, currency=currency)


@router.post("/{request_id}/jobs", response_model=PrintJobResponse, status_code=status.HTTP_201_CREATED)
async def create_print_job(
    request_id: str,
    payload: PrintJobCreateInput,
    request: Request,
    ctx: ShopContext = Depends(get_shop_context),
    db: Session = Depends(get_db),
):
    if payload.spooler_status not in SpoolerStatus.ALL:
        raise HTTPException(status_code=400, detail=f"Invalid spooler_status '{payload.spooler_status}'.")

    req = (
        db.query(PrintRequest)
        .filter(PrintRequest.id == request_id, PrintRequest.shop_id == ctx.shop.id)
        .first()
    )
    if req is None:
        raise HTTPException(status_code=404, detail="Print request not found.")

    if req.status not in (RequestStatus.APPROVED, RequestStatus.PRINTING):
        raise HTTPException(
            status_code=400,
            detail=f"Request must be APPROVED before submitting a print job (current: {req.status}).",
        )

    attempt_num = (
        db.query(PrintJob)
        .filter(
            PrintJob.request_id == req.id,
            PrintJob.document_id == payload.document_id,
        )
        .count()
        + 1
    )

    job = PrintJob(
        request_id=req.id,
        document_id=payload.document_id,
        shop_id=ctx.shop.id,
        printer_id=payload.printer_id,
        printer_system_name=payload.printer_system_name,
        windows_spooler_job_id=payload.windows_spooler_job_id,
        attempt_number=attempt_num,
        spooler_status=payload.spooler_status,
        raw_spooler_state=payload.raw_spooler_state,
        capability_warnings=payload.capability_warnings,
        error_message=payload.error_message,
        submitted_by_user_id=ctx.user.id,
        started_at=utcnow() if payload.spooler_status == SpoolerStatus.PROCESSING else None,
    )
    db.add(job)

    if payload.spooler_status == SpoolerStatus.FAILED:
        transition_request_status(
            db,
            shop_id=ctx.shop.id,
            request_id=req.id,
            new_status=RequestStatus.FAILED,
            user_id=ctx.user.id,
        )
    elif req.status == RequestStatus.APPROVED:
        transition_request_status(
            db,
            shop_id=ctx.shop.id,
            request_id=req.id,
            new_status=RequestStatus.PRINTING,
            user_id=ctx.user.id,
        )

    record_audit_log(
        db,
        shop_id=ctx.shop.id,
        actor_user_id=ctx.user.id,
        action="print_job.submitted",
        resource_type="print_job",
        resource_id=job.id,
        metadata={
            "queue_number": req.queue_number,
            "printer": payload.printer_system_name,
            "spooler_job_id": payload.windows_spooler_job_id,
            "spooler_status": payload.spooler_status,
            "warnings": payload.capability_warnings,
        },
        request=request,
    )
    db.commit()
    db.refresh(job)
    db.refresh(req)
    await _broadcast_request_state(req, "request.printing")
    return serialize_job(job)


@router.patch("/{request_id}/jobs/{job_id}", response_model=PrintJobResponse)
async def update_print_job(
    request_id: str,
    job_id: str,
    payload: PrintJobUpdateInput,
    request: Request,
    ctx: ShopContext = Depends(get_shop_context),
    db: Session = Depends(get_db),
):
    if payload.spooler_status not in SpoolerStatus.ALL:
        raise HTTPException(status_code=400, detail=f"Invalid spooler_status '{payload.spooler_status}'.")

    job = (
        db.query(PrintJob)
        .filter(
            PrintJob.id == job_id,
            PrintJob.request_id == request_id,
            PrintJob.shop_id == ctx.shop.id,
        )
        .first()
    )
    if job is None:
        raise HTTPException(status_code=404, detail="Print job not found.")

    req = db.get(PrintRequest, request_id)
    now = utcnow()

    job.spooler_status = payload.spooler_status
    if payload.windows_spooler_job_id is not None:
        job.windows_spooler_job_id = payload.windows_spooler_job_id
    if payload.raw_spooler_state is not None:
        job.raw_spooler_state = payload.raw_spooler_state
    if payload.capability_warnings is not None:
        job.capability_warnings = payload.capability_warnings
    if payload.error_message is not None:
        job.error_message = payload.error_message

    if payload.spooler_status == SpoolerStatus.PROCESSING and job.started_at is None:
        job.started_at = now
    if payload.spooler_status in (SpoolerStatus.COMPLETED, SpoolerStatus.FAILED, SpoolerStatus.CANCELLED):
        job.completed_at = now

    if req is not None:
        if payload.final_price is not None:
            req.final_price = payload.final_price

        if payload.spooler_status == SpoolerStatus.FAILED:
            if req.status not in RequestStatus.TERMINAL:
                transition_request_status(
                    db,
                    shop_id=ctx.shop.id,
                    request_id=req.id,
                    new_status=RequestStatus.FAILED,
                    user_id=ctx.user.id,
                )
        elif payload.mark_request_completed and payload.spooler_status in (
            SpoolerStatus.COMPLETED,
            SpoolerStatus.STATUS_UNKNOWN,
        ):
            if req.status not in RequestStatus.TERMINAL:
                transition_request_status(
                    db,
                    shop_id=ctx.shop.id,
                    request_id=req.id,
                    new_status=RequestStatus.COMPLETED,
                    user_id=ctx.user.id,
                )
                if ctx.shop.settings and ctx.shop.settings.delete_after_print:
                    purge_request_documents(
                        db, req, reason="delete_after_print", actor_user_id=ctx.user.id
                    )

    record_audit_log(
        db,
        shop_id=ctx.shop.id,
        actor_user_id=ctx.user.id,
        action="print_job.updated",
        resource_type="print_job",
        resource_id=job.id,
        metadata={
            "spooler_status": job.spooler_status,
            "raw_spooler_state": job.raw_spooler_state,
            "mark_request_completed": payload.mark_request_completed,
        },
        request=request,
    )
    db.commit()
    db.refresh(job)
    if req is not None:
        db.refresh(req)
        await _broadcast_request_state(req, "request.updated")
    return serialize_job(job)


@router.post("/{request_id}/purge-documents")
def manual_purge_documents(
    request_id: str,
    ctx: ShopContext = Depends(get_shop_context),
    db: Session = Depends(get_db),
):
    req = (
        db.query(PrintRequest)
        .filter(PrintRequest.id == request_id, PrintRequest.shop_id == ctx.shop.id)
        .first()
    )
    if req is None:
        raise HTTPException(status_code=404, detail="Print request not found.")
    count = purge_request_documents(db, req, reason="manual_operator_purge", actor_user_id=ctx.user.id)
    db.commit()
    return {"purged_documents": count}


@router.post("/{request_id}/payments", response_model=PaymentResponse)
def record_request_payment(
    request_id: str,
    payload: RecordPaymentRequest,
    request: Request,
    ctx: ShopContext = Depends(get_shop_context),
    db: Session = Depends(get_db),
):
    req = (
        db.query(PrintRequest)
        .filter(PrintRequest.id == request_id, PrintRequest.shop_id == ctx.shop.id)
        .first()
    )
    if req is None:
        raise HTTPException(status_code=404, detail="Print request not found.")

    currency = ctx.shop.settings.currency if ctx.shop.settings else "INR"
    payment = db.query(Payment).filter(Payment.request_id == req.id, Payment.shop_id == ctx.shop.id).first()
    if payment is None:
        payment = Payment(
            shop_id=ctx.shop.id,
            request_id=req.id,
            amount=payload.amount,
            currency=currency,
        )
        db.add(payment)

    payment.amount = payload.amount
    payment.method = payload.method
    payment.status = payload.status
    payment.reference_code = payload.reference_code
    payment.notes = payload.notes
    payment.recorded_by_user_id = ctx.user.id
    if payload.status == "paid":
        payment.paid_at = utcnow()
        req.final_price = payload.amount

    record_audit_log(
        db,
        shop_id=ctx.shop.id,
        actor_user_id=ctx.user.id,
        action="payment.recorded",
        resource_type="payment",
        resource_id=payment.id,
        metadata={"amount": str(payload.amount), "method": payload.method, "status": payload.status},
        request=request,
    )
    db.commit()
    db.refresh(payment)
    return PaymentResponse(
        id=payment.id,
        shop_id=payment.shop_id,
        request_id=payment.request_id,
        amount=payment.amount,
        currency=payment.currency,
        method=payment.method,
        status=payment.status,
        reference_code=payment.reference_code,
        paid_at=payment.paid_at,
        notes=payment.notes,
        created_at=payment.created_at,
    )
