from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, EmailStr, Field


class PrinterUpsertRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=180)
    system_name: str = Field(..., min_length=1, max_length=255)
    driver_name: Optional[str] = Field(default=None, max_length=255)
    port_name: Optional[str] = Field(default=None, max_length=255)
    is_default: bool = False
    is_online: bool = True
    status_text: str = Field(default="Ready", max_length=120)
    supports_color: bool = True
    supports_duplex: bool = False
    supported_paper_sizes: List[str] = Field(default_factory=lambda: ["A4"])
    default_paper_size: str = Field(default="A4", max_length=32)
    max_copies: int = Field(default=99, ge=1, le=999)
    capabilities_json: Dict[str, Any] = Field(default_factory=dict)


class PrinterSyncRequest(BaseModel):
    printers: List[PrinterUpsertRequest]


class PrinterResponse(BaseModel):
    id: str
    shop_id: str
    name: str
    system_name: str
    driver_name: Optional[str] = None
    port_name: Optional[str] = None
    is_default: bool
    is_online: bool
    status_text: str
    supports_color: bool
    supports_duplex: bool
    supported_paper_sizes: List[str]
    default_paper_size: str
    max_copies: int
    capabilities_json: Dict[str, Any]
    last_heartbeat_at: Optional[datetime] = None


class ShopSettingsUpdateRequest(BaseModel):
    bw_price_per_page: Optional[Decimal] = Field(default=None, ge=Decimal("0.00"), le=Decimal("1000.00"))
    color_price_per_page: Optional[Decimal] = Field(default=None, ge=Decimal("0.00"), le=Decimal("2000.00"))
    duplex_discount_percent: Optional[Decimal] = Field(default=None, ge=Decimal("0.00"), le=Decimal("90.00"))
    a3_multiplier: Optional[Decimal] = Field(default=None, ge=Decimal("1.00"), le=Decimal("10.00"))
    currency: Optional[str] = Field(default=None, max_length=8)
    accepted_file_types: Optional[List[str]] = None
    supported_paper_sizes: Optional[List[str]] = None
    max_upload_size_mb: Optional[int] = Field(default=None, ge=1, le=100)
    max_files_per_request: Optional[int] = Field(default=None, ge=1, le=25)
    operating_hours: Optional[Dict[str, Any]] = None
    printing_instructions: Optional[str] = Field(default=None, max_length=2000)
    delete_after_print: Optional[bool] = None
    retention_hours: Optional[int] = Field(default=None, ge=1, le=720)
    notify_sound_enabled: Optional[bool] = None
    require_approval: Optional[bool] = None


class ShopSettingsResponse(BaseModel):
    bw_price_per_page: Decimal
    color_price_per_page: Decimal
    duplex_discount_percent: Decimal
    a3_multiplier: Decimal
    currency: str
    accepted_file_types: List[str]
    supported_paper_sizes: List[str]
    max_upload_size_mb: int
    max_files_per_request: int
    operating_hours: Dict[str, Any]
    printing_instructions: str
    delete_after_print: bool
    retention_hours: int
    notify_sound_enabled: bool
    require_approval: bool


class ShopUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=180)
    owner_name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    business_email: Optional[EmailStr] = None
    mobile_number: Optional[str] = Field(default=None, min_length=7, max_length=20)
    address: Optional[str] = Field(default=None, min_length=4, max_length=500)
    city: Optional[str] = Field(default=None, min_length=2, max_length=100)
    state: Optional[str] = Field(default=None, min_length=2, max_length=100)
    pincode: Optional[str] = Field(default=None, min_length=4, max_length=20)
    is_accepting_requests: Optional[bool] = None


class OnboardingStepUpdateRequest(BaseModel):
    step: int = Field(..., ge=1, le=6)
    completed: bool = False


class ShopDetailResponse(BaseModel):
    id: str
    slug: str
    name: str
    owner_name: str
    business_email: str
    mobile_number: str
    address: str
    city: str
    state: str
    pincode: str
    has_logo: bool
    logo_url: Optional[str] = None
    is_active: bool
    is_accepting_requests: bool
    status: str
    onboarding_step: int
    onboarding_completed: bool
    subscription_status: str
    desktop_online: bool
    desktop_last_seen_at: Optional[datetime] = None
    customer_upload_url: str
    settings: ShopSettingsResponse
    printers: List[PrinterResponse] = Field(default_factory=list)
    created_at: datetime


class PricingRuleCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    paper_size: str = Field(default="A4", max_length=32)
    color_mode: str = Field(..., pattern="^(bw|color)$")
    sides: str = Field(default="single", pattern="^(single|double)$")
    min_pages: int = Field(default=1, ge=1)
    max_pages: Optional[int] = Field(default=None, ge=1)
    price_per_page: Decimal = Field(..., ge=Decimal("0.00"), le=Decimal("5000.00"))
    is_active: bool = True


class PricingRuleResponse(BaseModel):
    id: str
    shop_id: str
    name: str
    paper_size: str
    color_mode: str
    sides: str
    min_pages: int
    max_pages: Optional[int] = None
    price_per_page: Decimal
    is_active: bool
