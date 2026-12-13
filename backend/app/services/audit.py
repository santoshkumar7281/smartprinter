from typing import Any, Dict, Optional

from fastapi import Request
from sqlalchemy.orm import Session

from app.models.system import AuditLog


def record_audit_log(
    db: Session,
    *,
    action: str,
    resource_type: str,
    resource_id: Optional[str] = None,
    shop_id: Optional[str] = None,
    actor_user_id: Optional[str] = None,
    actor_type: str = "user",
    metadata: Optional[Dict[str, Any]] = None,
    request: Optional[Request] = None,
) -> AuditLog:
    ip_address = None
    user_agent = None
    if request is not None:
        ip_address = request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (
            request.client.host if request.client else None
        )
        user_agent = (request.headers.get("user-agent") or "")[:255] or None

    entry = AuditLog(
        shop_id=shop_id,
        actor_user_id=actor_user_id,
        actor_type=actor_type,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        ip_address=ip_address,
        user_agent=user_agent,
        metadata_json=metadata or {},
    )
    db.add(entry)
    return entry
