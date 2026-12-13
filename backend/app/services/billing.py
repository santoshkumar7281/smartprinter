import csv
import io
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import List, Optional

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet
from sqlalchemy.orm import Session

from app.db.base import utcnow
from app.models.billing import Payment
from app.models.printer import Printer
from app.models.printing import PrintRequest, RequestStatus
from app.models.shop import Shop
from app.schemas.billing import BillingAnalyticsResponse, DailySeriesPoint, DashboardStatsResponse


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def is_desktop_online(shop: Shop, threshold_seconds: int = 90) -> bool:
    if shop.desktop_last_seen_at is None:
        return False
    delta = utcnow() - _ensure_utc(shop.desktop_last_seen_at)
    return delta.total_seconds() <= threshold_seconds


def compute_dashboard_stats(db: Session, shop: Shop) -> DashboardStatsResponse:
    now = utcnow()
    start_of_day = now.replace(hour=0, minute=0, second=0, microsecond=0)

    all_requests = db.query(PrintRequest).filter(PrintRequest.shop_id == shop.id).all()
    today_requests = [r for r in all_requests if _ensure_utc(r.created_at) >= start_of_day]

    total_today = len(today_requests)
    pending = sum(
        1
        for r in all_requests
        if r.status in (RequestStatus.UPLOADED, RequestStatus.WAITING_APPROVAL, RequestStatus.APPROVED)
    )
    printing = sum(1 for r in all_requests if r.status == RequestStatus.PRINTING)
    completed_today = sum(1 for r in today_requests if r.status == RequestStatus.COMPLETED)
    failed_today = sum(1 for r in today_requests if r.status == RequestStatus.FAILED)

    today_revenue = sum(
        (
            Decimal(r.final_price if r.final_price is not None else r.estimated_price)
            for r in today_requests
            if r.status == RequestStatus.COMPLETED
        ),
        Decimal("0.00"),
    )

    active_printers = (
        db.query(Printer)
        .filter(Printer.shop_id == shop.id, Printer.is_online.is_(True))
        .count()
    )
    currency = shop.settings.currency if shop.settings else "INR"

    return DashboardStatsResponse(
        total_requests_today=total_today,
        pending_requests=pending,
        currently_printing=printing,
        completed_requests_today=completed_today,
        failed_requests_today=failed_today,
        today_revenue=today_revenue,
        currency=currency,
        desktop_online=is_desktop_online(shop),
        active_printers=active_printers,
    )


def compute_billing_analytics(db: Session, shop: Shop, days: int = 14) -> BillingAnalyticsResponse:
    now = utcnow()
    start_of_day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week_ago = start_of_day - timedelta(days=6)
    month_ago = start_of_day - timedelta(days=29)

    requests: List[PrintRequest] = (
        db.query(PrintRequest)
        .filter(PrintRequest.shop_id == shop.id)
        .order_by(PrintRequest.created_at.desc())
        .all()
    )

    daily_earnings = Decimal("0.00")
    weekly_earnings = Decimal("0.00")
    monthly_earnings = Decimal("0.00")
    total_revenue = Decimal("0.00")

    total_pages = 0
    bw_pages = 0
    color_pages = 0
    completed_count = 0
    failed_count = 0
    cancelled_count = 0
    rejected_count = 0
    pending_count = 0

    series_map = {}
    for offset in range(days - 1, -1, -1):
        day_str = (start_of_day - timedelta(days=offset)).strftime("%Y-%m-%d")
        series_map[day_str] = {
            "date": day_str,
            "requests": 0,
            "completed": 0,
            "pages": 0,
            "revenue": Decimal("0.00"),
        }

    for r in requests:
        created = _ensure_utc(r.created_at)
        day_key = created.strftime("%Y-%m-%d")
        if day_key in series_map:
            series_map[day_key]["requests"] += 1

        if r.status == RequestStatus.COMPLETED:
            completed_count += 1
            amount = Decimal(r.final_price if r.final_price is not None else r.estimated_price)
            total_revenue += amount
            total_pages += r.total_pages
            bw_pages += r.bw_pages
            color_pages += r.color_pages

            if created >= start_of_day:
                daily_earnings += amount
            if created >= week_ago:
                weekly_earnings += amount
            if created >= month_ago:
                monthly_earnings += amount
            if day_key in series_map:
                series_map[day_key]["completed"] += 1
                series_map[day_key]["pages"] += r.total_pages
                series_map[day_key]["revenue"] += amount
        elif r.status == RequestStatus.FAILED:
            failed_count += 1
        elif r.status == RequestStatus.CANCELLED:
            cancelled_count += 1
        elif r.status == RequestStatus.REJECTED:
            rejected_count += 1
        else:
            pending_count += 1

    currency = shop.settings.currency if shop.settings else "INR"
    return BillingAnalyticsResponse(
        currency=currency,
        daily_earnings=daily_earnings,
        weekly_earnings=weekly_earnings,
        monthly_earnings=monthly_earnings,
        total_revenue_all_time=total_revenue,
        total_printing_pages=total_pages,
        bw_page_count=bw_pages,
        color_page_count=color_pages,
        completed_requests=completed_count,
        failed_requests=failed_count,
        cancelled_requests=cancelled_count,
        rejected_requests=rejected_count,
        pending_requests=pending_count,
        daily_series=[DailySeriesPoint(**v) for v in series_map.values()],
    )


def export_billing_csv(
    db: Session,
    shop: Shop,
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
) -> bytes:
    query = db.query(PrintRequest).filter(PrintRequest.shop_id == shop.id)
    if date_from:
        query = query.filter(PrintRequest.created_at >= date_from)
    if date_to:
        query = query.filter(PrintRequest.created_at <= date_to)
    rows = query.order_by(PrintRequest.created_at.desc()).all()

    currency = shop.settings.currency if shop.settings else "INR"
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(
        [
            "Queue Number",
            "Created UTC",
            "Status",
            "Total Pages",
            "B&W Pages",
            "Color Pages",
            "Total Copies",
            f"Estimated ({currency})",
            f"Final ({currency})",
            "Payment Status",
            "Documents",
        ]
    )
    for r in rows:
        pay_status = r.payments[-1].status if r.payments else "pending"
        doc_names = "; ".join(d.original_filename for d in r.documents)
        writer.writerow(
            [
                r.queue_number,
                _ensure_utc(r.created_at).strftime("%Y-%m-%d %H:%M:%S"),
                r.status,
                r.total_pages,
                r.bw_pages,
                r.color_pages,
                r.total_copies,
                f"{Decimal(r.estimated_price):.2f}",
                f"{Decimal(r.final_price):.2f}" if r.final_price is not None else "",
                pay_status,
                doc_names,
            ]
        )
    return out.getvalue().encode("utf-8-sig")


def export_billing_pdf(db: Session, shop: Shop) -> bytes:
    analytics = compute_billing_analytics(db, shop, days=14)
    recent_requests = (
        db.query(PrintRequest)
        .filter(PrintRequest.shop_id == shop.id)
        .order_by(PrintRequest.created_at.desc())
        .limit(50)
        .all()
    )

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=15 * mm)
    styles = getSampleStyleSheet()
    elements = []

    elements.append(Paragraph(f"<b>SmartPrinter Billing & Usage Report — {shop.name}</b>", styles["Title"]))
    elements.append(
        Paragraph(
            f"{shop.address}, {shop.city}, {shop.state} • Generated {utcnow().strftime('%Y-%m-%d %H:%M UTC')}",
            styles["Normal"],
        )
    )
    elements.append(Spacer(1, 8 * mm))

    summary_data = [
        ["Metric", "Value", "Metric", "Value"],
        [
            "Daily Earnings",
            f"{analytics.currency} {analytics.daily_earnings:.2f}",
            "Total Printed Pages",
            str(analytics.total_printing_pages),
        ],
        [
            "Weekly Earnings",
            f"{analytics.currency} {analytics.weekly_earnings:.2f}",
            "B&W Pages",
            str(analytics.bw_page_count),
        ],
        [
            "Monthly Earnings",
            f"{analytics.currency} {analytics.monthly_earnings:.2f}",
            "Colour Pages",
            str(analytics.color_page_count),
        ],
        [
            "Completed Requests",
            str(analytics.completed_requests),
            "Failed / Rejected / Cancelled",
            f"{analytics.failed_requests} / {analytics.rejected_requests} / {analytics.cancelled_requests}",
        ],
    ]
    summary_table = Table(summary_data, colWidths=[45 * mm, 45 * mm, 50 * mm, 40 * mm])
    summary_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("BACKGROUND", (0, 1), (-1, -1), colors.HexColor("#F8FAFC")),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.append(summary_table)
    elements.append(Spacer(1, 8 * mm))
    elements.append(Paragraph("<b>Recent Print Requests (Last 50)</b>", styles["Heading2"]))
    elements.append(Spacer(1, 3 * mm))

    table_data = [["Queue No.", "Date (UTC)", "Status", "Pages", "Price"]]
    for r in recent_requests:
        amt = r.final_price if r.final_price is not None else r.estimated_price
        table_data.append(
            [
                r.queue_number,
                _ensure_utc(r.created_at).strftime("%Y-%m-%d %H:%M"),
                r.status,
                f"{r.total_pages} ({r.bw_pages}BW/{r.color_pages}C)",
                f"{analytics.currency} {Decimal(amt):.2f}",
            ]
        )
    req_table = Table(table_data, colWidths=[34 * mm, 36 * mm, 34 * mm, 44 * mm, 32 * mm])
    req_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2563EB")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(req_table)
    doc.build(elements)
    return buf.getvalue()
