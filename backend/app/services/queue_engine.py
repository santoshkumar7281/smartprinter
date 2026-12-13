import logging
from datetime import timedelta
from typing import Optional, Tuple

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.base import utcnow
from app.models.printing import PrintRequest, QueueEntry, RequestStatus

logger = logging.getLogger(__name__)

LOCK_TTL_MINUTES = 15

ALLOWED_TRANSITIONS = {
    RequestStatus.UPLOADED: {RequestStatus.WAITING_APPROVAL, RequestStatus.CANCELLED},
    RequestStatus.WAITING_APPROVAL: {
        RequestStatus.APPROVED,
        RequestStatus.REJECTED,
        RequestStatus.CANCELLED,
    },
    RequestStatus.APPROVED: {
        RequestStatus.PRINTING,
        RequestStatus.COMPLETED,
        RequestStatus.FAILED,
        RequestStatus.CANCELLED,
    },
    RequestStatus.PRINTING: {
        RequestStatus.COMPLETED,
        RequestStatus.FAILED,
        RequestStatus.CANCELLED,
    },
    RequestStatus.FAILED: {
        RequestStatus.WAITING_APPROVAL,
        RequestStatus.APPROVED,
        RequestStatus.CANCELLED,
    },
    RequestStatus.COMPLETED: set(),
    RequestStatus.REJECTED: set(),
    RequestStatus.CANCELLED: set(),
}


def format_queue_number(year: int, sequence_number: int) -> str:
    return f"SP-{year}-{sequence_number:05d}"


def allocate_queue_entry_atomic(
    db: Session,
    *,
    shop_id: str,
    request_obj: PrintRequest,
    max_retries: int = 8,
) -> QueueEntry:
    """
    Concurrency-safe queue number allocation (`SP-YYYY-00001`).
    Protected by DB UniqueConstraint(shop_id, queue_year, sequence_number) plus retry-on-conflict
    inside nested savepoints so concurrent customer submissions never collide or fail.
    """
    year = utcnow().year

    for attempt in range(max_retries):
        try:
            with db.begin_nested():
                max_seq = (
                    db.query(func.max(QueueEntry.sequence_number))
                    .filter(QueueEntry.shop_id == shop_id, QueueEntry.queue_year == year)
                    .scalar()
                )
                next_seq = (max_seq or 0) + 1
                queue_number = format_queue_number(year, next_seq)

                active_count = (
                    db.query(func.count(QueueEntry.id))
                    .filter(
                        QueueEntry.shop_id == shop_id,
                        QueueEntry.state.in_(["QUEUED", "LOCKED", "PROCESSING"]),
                    )
                    .scalar()
                    or 0
                )

                request_obj.queue_number = queue_number
                db.add(request_obj)
                db.flush()

                entry = QueueEntry(
                    shop_id=shop_id,
                    request_id=request_obj.id,
                    queue_year=year,
                    sequence_number=next_seq,
                    queue_number=queue_number,
                    position=active_count + 1,
                    priority=0,
                    state="QUEUED",
                )
                db.add(entry)
                db.flush()
                return entry
        except IntegrityError:
            logger.info(
                "Queue sequence contention for shop=%s attempt=%d, retrying.",
                shop_id,
                attempt + 1,
            )
            continue

    raise RuntimeError("Could not allocate a unique queue number due to high concurrency. Please retry.")


def compute_queue_position(db: Session, shop_id: str, request_id: str) -> Optional[int]:
    entry = (
        db.query(QueueEntry)
        .filter(QueueEntry.shop_id == shop_id, QueueEntry.request_id == request_id)
        .first()
    )
    if entry is None or entry.state not in ("QUEUED", "LOCKED", "PROCESSING"):
        return None

    ahead = (
        db.query(func.count(QueueEntry.id))
        .filter(
            QueueEntry.shop_id == shop_id,
            QueueEntry.state.in_(["QUEUED", "LOCKED", "PROCESSING"]),
            (
                (QueueEntry.priority > entry.priority)
                | (
                    (QueueEntry.priority == entry.priority)
                    & (QueueEntry.sequence_number < entry.sequence_number)
                )
            ),
        )
        .scalar()
        or 0
    )
    return ahead + 1


def _load_locked_request(db: Session, shop_id: str, request_id: str) -> Optional[PrintRequest]:
    stmt = select(PrintRequest).where(
        PrintRequest.id == request_id, PrintRequest.shop_id == shop_id
    )
    dialect_name = db.bind.dialect.name if db.bind is not None else ""
    if dialect_name == "postgresql":
        stmt = stmt.with_for_update()
    return db.execute(stmt).scalar_one_or_none()


def assert_transition(current_status: str, new_status: str) -> None:
    allowed = ALLOWED_TRANSITIONS.get(current_status, set())
    if new_status not in allowed:
        raise ValueError(
            f"Cannot transition request from '{current_status}' to '{new_status}'."
        )


def approve_and_lock_request(
    db: Session,
    *,
    shop_id: str,
    request_id: str,
    user_id: str,
    printer_id: Optional[str] = None,
    expected_version: Optional[int] = None,
) -> Tuple[PrintRequest, bool]:
    """
    Atomically lock and approve a print request, preventing duplicate printing
    by two operators/desktop instances simultaneously.
    """
    req = _load_locked_request(db, shop_id, request_id)
    if req is None:
        raise LookupError("Print request not found.")

    if expected_version is not None and req.version != expected_version:
        raise PermissionError("Request was modified by another operator. Please refresh.")

    now = utcnow()
    # Prevent duplicate approval if already locked by someone else and lock not expired
    if req.status in (RequestStatus.APPROVED, RequestStatus.PRINTING):
        if req.locked_by_user_id and req.locked_by_user_id != user_id:
            if req.locked_at and (now - req.locked_at) < timedelta(minutes=LOCK_TTL_MINUTES):
                raise PermissionError(
                    "Request is currently locked and being processed by another operator."
                )
        # Idempotent if same operator already approved and hasn't finished
        if req.status == RequestStatus.APPROVED and req.locked_by_user_id == user_id:
            return req, False
        raise ValueError(f"Request is already in status '{req.status}'.")

    assert_transition(req.status, RequestStatus.APPROVED)

    req.status = RequestStatus.APPROVED
    req.locked_by_user_id = user_id
    req.locked_at = now
    req.approved_by_user_id = user_id
    req.approved_at = now
    if printer_id:
        req.printer_id = printer_id
    req.version += 1

    if req.queue_entry:
        req.queue_entry.state = "LOCKED"
        req.queue_entry.locked_until = now + timedelta(minutes=LOCK_TTL_MINUTES)

    db.flush()
    return req, True


def transition_request_status(
    db: Session,
    *,
    shop_id: str,
    request_id: str,
    new_status: str,
    user_id: Optional[str] = None,
    rejection_reason: Optional[str] = None,
) -> PrintRequest:
    req = _load_locked_request(db, shop_id, request_id)
    if req is None:
        raise LookupError("Print request not found.")

    if req.status != new_status:
        assert_transition(req.status, new_status)

    now = utcnow()
    req.status = new_status
    req.version += 1

    if new_status == RequestStatus.REJECTED:
        req.rejection_reason = rejection_reason
        req.locked_by_user_id = None
        req.locked_at = None
        if req.queue_entry:
            req.queue_entry.state = "CANCELLED"
            req.queue_entry.locked_until = None
    elif new_status == RequestStatus.CANCELLED:
        req.locked_by_user_id = None
        req.locked_at = None
        if req.queue_entry:
            req.queue_entry.state = "CANCELLED"
            req.queue_entry.locked_until = None
    elif new_status == RequestStatus.PRINTING:
        if user_id:
            req.locked_by_user_id = user_id
            req.locked_at = now
        if req.queue_entry:
            req.queue_entry.state = "PROCESSING"
            req.queue_entry.locked_until = now + timedelta(minutes=LOCK_TTL_MINUTES)
    elif new_status == RequestStatus.COMPLETED:
        req.completed_at = now
        if req.final_price is None:
            req.final_price = req.estimated_price
        req.locked_by_user_id = None
        req.locked_at = None
        if req.queue_entry:
            req.queue_entry.state = "DONE"
            req.queue_entry.locked_until = None
    elif new_status == RequestStatus.FAILED:
        req.locked_by_user_id = None
        req.locked_at = None
        if req.queue_entry:
            req.queue_entry.state = "FAILED"
            req.queue_entry.locked_until = None
    elif new_status == RequestStatus.WAITING_APPROVAL:
        # Retry puts request back into active queue cleanly
        req.rejection_reason = None
        req.locked_by_user_id = None
        req.locked_at = None
        if req.queue_entry:
            req.queue_entry.state = "QUEUED"
            req.queue_entry.locked_until = None

    db.flush()
    return req
