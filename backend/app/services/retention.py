import asyncio
import logging
from typing import Optional

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.base import utcnow
from app.db.session import SessionLocal
from app.models.printing import PrintDocument, PrintRequest
from app.services.audit import record_audit_log
from app.storage.service import get_storage_backend

logger = logging.getLogger(__name__)


def purge_request_documents(
    db: Session,
    request_obj: PrintRequest,
    *,
    reason: str = "retention_policy",
    actor_user_id: Optional[str] = None,
) -> int:
    """Securely wipe all non-deleted files attached to a PrintRequest."""
    storage = get_storage_backend()
    now = utcnow()
    purged_count = 0

    docs = (
        db.query(PrintDocument)
        .filter(PrintDocument.request_id == request_obj.id, PrintDocument.is_deleted.is_(False))
        .all()
    )
    for doc in docs:
        storage.delete(doc.storage_key)
        doc.is_deleted = True
        doc.deleted_at = now
        purged_count += 1

    request_obj.documents_purged = True
    if purged_count > 0:
        record_audit_log(
            db,
            shop_id=request_obj.shop_id,
            actor_user_id=actor_user_id,
            actor_type="user" if actor_user_id else "system",
            action="documents.purged",
            resource_type="print_request",
            resource_id=request_obj.id,
            metadata={"queue_number": request_obj.queue_number, "count": purged_count, "reason": reason},
        )
    return purged_count


def sweep_expired_documents(db: Session) -> int:
    now = utcnow()
    expired_requests = (
        db.query(PrintRequest)
        .filter(
            PrintRequest.documents_purged.is_(False),
            PrintRequest.retention_expires_at <= now,
        )
        .all()
    )
    total_purged = 0
    for req in expired_requests:
        total_purged += purge_request_documents(db, req, reason="retention_expired")
    if expired_requests:
        db.commit()
        logger.info(
            "Retention sweep purged %d documents across %d expired requests.",
            total_purged,
            len(expired_requests),
        )
    return total_purged


async def retention_worker_loop(stop_event: asyncio.Event) -> None:
    settings = get_settings()
    interval = max(30, settings.retention_sweep_interval_seconds)
    while not stop_event.is_set():
        try:
            db = SessionLocal()
            try:
                sweep_expired_documents(db)
            finally:
                db.close()
        except Exception as exc:
            logger.exception("Error during retention sweep: %s", exc)
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval)
        except asyncio.TimeoutError:
            continue
