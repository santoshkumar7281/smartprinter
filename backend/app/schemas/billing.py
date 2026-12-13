from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, Field


class DailySeriesPoint(BaseModel):
    date: str
    requests: int
    completed: int
    pages: int
    revenue: Decimal


class DashboardStatsResponse(BaseModel):
    total_requests_today: int
    pending_requests: int
    currently_printing: int
    completed_requests_today: int
    failed_requests_today: int
    today_revenue: Decimal
    currency: str = "INR"
    desktop_online: bool
    active_printers: int


class BillingAnalyticsResponse(BaseModel):
    currency: str
    daily_earnings: Decimal
    weekly_earnings: Decimal
    monthly_earnings: Decimal
    total_revenue_all_time: Decimal
    total_printing_pages: int
    bw_page_count: int
    color_page_count: int
    completed_requests: int
    failed_requests: int
    cancelled_requests: int
    rejected_requests: int
    pending_requests: int
    daily_series: List[DailySeriesPoint] = Field(default_factory=list)


class RecordPaymentRequest(BaseModel):
    amount: Decimal = Field(..., ge=Decimal("0.00"))
    method: str = Field(default="cash", pattern="^(cash|upi_manual|card_manual|unpaid|external_gateway)$")
    status: str = Field(default="paid", pattern="^(pending|paid|refunded|waived)$")
    reference_code: Optional[str] = Field(default=None, max_length=128)
    notes: Optional[str] = Field(default=None, max_length=500)


class PaymentResponse(BaseModel):
    id: str
    shop_id: str
    request_id: Optional[str] = None
    amount: Decimal
    currency: str
    method: str
    status: str
    reference_code: Optional[str] = None
    paid_at: Optional[datetime] = None
    notes: Optional[str] = None
    created_at: datetime
