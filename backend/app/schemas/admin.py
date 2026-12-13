from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, EmailStr, Field


class SupportContactCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    email: EmailStr
    phone: Optional[str] = Field(default=None, max_length=32)
    subject: str = Field(..., min_length=3, max_length=200)
    message: str = Field(..., min_length=10, max_length=4000)
    shop_id: Optional[str] = None


class SupportContactUpdateRequest(BaseModel):
    status: Optional[str] = Field(default=None, pattern="^(open|in_progress|resolved|closed)$")
    admin_notes: Optional[str] = Field(default=None, max_length=2000)


class SupportContactResponse(BaseModel):
    id: str
    shop_id: Optional[str] = None
    name: str
    email: str
    phone: Optional[str] = None
    subject: str
    message: str
    status: str
    admin_notes: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class SubscriptionPlanCreateRequest(BaseModel):
    code: str = Field(..., min_length=2, max_length=50)
    name: str = Field(..., min_length=2, max_length=120)
    description: str = Field(default="", max_length=1000)
    monthly_price_inr: Decimal = Field(..., ge=Decimal("0.00"))
    max_printers: int = Field(default=2, ge=1)
    max_employees: int = Field(default=3, ge=1)
    max_monthly_requests: int = Field(default=2000, ge=100)
    features_json: List[str] = Field(default_factory=list)
    is_active: bool = True


class SubscriptionPlanResponse(BaseModel):
    id: str
    code: str
    name: str
    description: str
    monthly_price_inr: Decimal
    max_printers: int
    max_employees: int
    max_monthly_requests: int
    features_json: List[str]
    is_active: bool


class AdminShopSummaryResponse(BaseModel):
    id: str
    slug: str
    name: str
    owner_name: str
    business_email: str
    city: str
    state: str
    status: str
    is_active: bool
    subscription_status: str
    subscription_plan_name: Optional[str] = None
    onboarding_completed: bool
    desktop_online: bool
    total_requests: int
    total_printers: int
    created_at: datetime


class AdminShopUpdateRequest(BaseModel):
    status: Optional[str] = Field(default=None, pattern="^(active|suspended|pending_setup)$")
    is_active: Optional[bool] = None
    subscription_status: Optional[str] = Field(
        default=None, pattern="^(trial|active|past_due|suspended|cancelled)$"
    )
    subscription_plan_id: Optional[str] = None


class PlatformHealthResponse(BaseModel):
    status: str
    database_ok: bool
    storage_ok: bool
    redis_configured: bool
    active_ws_shop_connections: int
    active_ws_customer_connections: int
    total_shops: int
    active_shops: int
    suspended_shops: int
    total_users: int
    total_requests: int
    requests_last_24h: int
    open_support_requests: int
    server_time_utc: datetime


class NotificationResponse(BaseModel):
    id: str
    shop_id: Optional[str] = None
    request_id: Optional[str] = None
    event_type: str
    title: str
    body: str
    payload_json: Dict[str, Any]
    is_read: bool
    created_at: datetime


class AuditLogResponse(BaseModel):
    id: str
    shop_id: Optional[str] = None
    actor_user_id: Optional[str] = None
    actor_type: str
    action: str
    resource_type: str
    resource_id: Optional[str] = None
    ip_address: Optional[str] = None
    metadata_json: Dict[str, Any]
    created_at: datetime
