from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class PublicShopResponse(BaseModel):
    id: str
    slug: str
    name: str
    city: str
    state: str
    address: str
    has_logo: bool
    logo_url: Optional[str] = None
    is_accepting_requests: bool
    desktop_online: bool
    availability_status: str  # open | closed | desktop_offline | suspended
    printing_instructions: str
    operating_hours: Dict[str, Any]
    bw_price_per_page: Decimal
    color_price_per_page: Decimal
    duplex_discount_percent: Decimal
    a3_multiplier: Decimal
    currency: str
    accepted_file_types: List[str]
    supported_paper_sizes: List[str]
    max_upload_size_mb: int
    max_files_per_request: int
    supports_color: bool
    supports_duplex: bool


class DocumentOptionInput(BaseModel):
    filename: str
    page_count: int = Field(..., ge=1, le=5000)
    copies: int = Field(default=1, ge=1, le=500)
    color_mode: str = Field(default="bw", pattern="^(bw|color)$")
    sides: str = Field(default="single", pattern="^(single|double)$")
    paper_size: str = Field(default="A4", max_length=32)
    page_range: str = Field(default="all", max_length=120)
    orientation: str = Field(default="portrait", pattern="^(portrait|landscape)$")


class PriceQuoteRequest(BaseModel):
    items: List[DocumentOptionInput] = Field(..., min_length=1)


class PriceQuoteItemResponse(BaseModel):
    filename: str
    page_count: int
    selected_page_count: int
    copies: int
    color_mode: str
    sides: str
    paper_size: str
    page_range: str
    orientation: str
    unit_price_per_page: Decimal
    line_total: Decimal


class PriceQuoteResponse(BaseModel):
    currency: str
    total_pages: int
    bw_pages: int
    color_pages: int
    total_copies: int
    estimated_price: Decimal
    items: List[PriceQuoteItemResponse]


class PrintDocumentResponse(BaseModel):
    id: str
    original_filename: str
    mime_type: str
    file_extension: str
    file_size_bytes: int
    page_count: int
    selected_page_count: int
    copies: int
    color_mode: str
    sides: str
    paper_size: str
    page_range: str
    orientation: str
    unit_price_per_page: Decimal
    line_total: Decimal
    malware_scan_status: str
    is_deleted: bool
    created_at: datetime


class PrintJobResponse(BaseModel):
    id: str
    document_id: Optional[str] = None
    printer_id: Optional[str] = None
    printer_system_name: str
    windows_spooler_job_id: Optional[int] = None
    attempt_number: int
    spooler_status: str
    raw_spooler_state: Optional[str] = None
    capability_warnings: List[str] = Field(default_factory=list)
    error_message: Optional[str] = None
    submitted_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None


class PrintRequestResponse(BaseModel):
    id: str
    shop_id: str
    queue_number: str
    queue_position: Optional[int] = None
    tracking_token: Optional[str] = None
    status: str
    customer_name: Optional[str] = None
    customer_phone: Optional[str] = None
    customer_note: Optional[str] = None
    rejection_reason: Optional[str] = None
    printer_id: Optional[str] = None
    total_pages: int
    bw_pages: int
    color_pages: int
    total_copies: int
    estimated_price: Decimal
    final_price: Optional[Decimal] = None
    currency: str = "INR"
    payment_status: str = "pending"
    documents_purged: bool
    retention_expires_at: datetime
    version: int
    documents: List[PrintDocumentResponse] = Field(default_factory=list)
    jobs: List[PrintJobResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
    completed_at: Optional[datetime] = None


class CustomerTrackingResponse(BaseModel):
    queue_number: str
    queue_position: Optional[int] = None
    shop_name: str
    shop_slug: str
    status: str
    rejection_reason: Optional[str] = None
    total_pages: int
    bw_pages: int
    color_pages: int
    total_copies: int
    estimated_price: Decimal
    final_price: Optional[Decimal] = None
    currency: str = "INR"
    can_cancel: bool
    documents: List[PrintDocumentResponse]
    jobs: List[PrintJobResponse]
    created_at: datetime
    updated_at: datetime
    completed_at: Optional[datetime] = None


class CustomerRequestSubmissionResponse(BaseModel):
    request_id: str
    queue_number: str
    queue_position: Optional[int] = None
    tracking_token: str
    tracking_url: str
    status: str
    total_pages: int
    bw_pages: int
    color_pages: int
    total_copies: int
    estimated_price: Decimal
    currency: str = "INR"
    documents: List[PrintDocumentResponse]
    created_at: datetime


class ApproveRequestInput(BaseModel):
    printer_id: Optional[str] = None
    expected_version: Optional[int] = None


class RejectRequestInput(BaseModel):
    reason: str = Field(..., min_length=2, max_length=500)


class PrintJobCreateInput(BaseModel):
    document_id: Optional[str] = None
    printer_id: Optional[str] = None
    printer_system_name: str = Field(..., min_length=1, max_length=255)
    windows_spooler_job_id: Optional[int] = None
    spooler_status: str = Field(default="SUBMITTED")
    raw_spooler_state: Optional[str] = None
    capability_warnings: List[str] = Field(default_factory=list)
    error_message: Optional[str] = None


class PrintJobUpdateInput(BaseModel):
    spooler_status: str
    windows_spooler_job_id: Optional[int] = None
    raw_spooler_state: Optional[str] = None
    capability_warnings: Optional[List[str]] = None
    error_message: Optional[str] = None
    mark_request_completed: bool = False
    final_price: Optional[Decimal] = None
