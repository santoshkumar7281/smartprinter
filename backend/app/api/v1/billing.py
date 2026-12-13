from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.api.deps import ShopContext, get_shop_context, require_shop_roles
from app.db.session import get_db
from app.schemas.billing import BillingAnalyticsResponse, DashboardStatsResponse
from app.services.billing import (
    compute_billing_analytics,
    compute_dashboard_stats,
    export_billing_csv,
    export_billing_pdf,
)

router = APIRouter(prefix="/shops/{shop_id}", tags=["Dashboard & Billing Analytics"])


@router.get("/dashboard", response_model=DashboardStatsResponse)
def get_shop_dashboard(
    ctx: ShopContext = Depends(get_shop_context),
    db: Session = Depends(get_db),
):
    return compute_dashboard_stats(db, ctx.shop)


@router.get("/analytics", response_model=BillingAnalyticsResponse)
def get_shop_analytics(
    days: int = Query(default=14, ge=7, le=90),
    ctx: ShopContext = Depends(get_shop_context),
    db: Session = Depends(get_db),
):
    return compute_billing_analytics(db, ctx.shop, days=days)


@router.get("/reports/export.csv")
def download_billing_csv(
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
    ctx: ShopContext = Depends(require_shop_roles(["owner", "manager"])),
    db: Session = Depends(get_db),
):
    csv_bytes = export_billing_csv(db, ctx.shop, date_from=date_from, date_to=date_to)
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{ctx.shop.slug}-billing-report.csv"'},
    )


@router.get("/reports/export.pdf")
def download_billing_pdf(
    ctx: ShopContext = Depends(require_shop_roles(["owner", "manager"])),
    db: Session = Depends(get_db),
):
    pdf_bytes = export_billing_pdf(db, ctx.shop)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{ctx.shop.slug}-billing-report.pdf"'},
    )
