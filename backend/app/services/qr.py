import io

import qrcode
from qrcode.constants import ERROR_CORRECT_H
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from app.core.config import get_settings
from app.models.shop import Shop


def build_customer_upload_url(shop_slug: str) -> str:
    settings = get_settings()
    base = settings.public_web_url.rstrip("/")
    return f"{base}/s/{shop_slug}"


def generate_qr_png_bytes(url: str, box_size: int = 12, border: int = 4) -> bytes:
    qr = qrcode.QRCode(
        version=None,
        error_correction=ERROR_CORRECT_H,
        box_size=box_size,
        border=border,
    )
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#0F172A", back_color="#FFFFFF").convert("RGB")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def generate_qr_poster_pdf_bytes(shop: Shop) -> bytes:
    """Generate a commercial print-ready A4 QR Counter Poster PDF for the shop."""
    upload_url = build_customer_upload_url(shop.slug)
    qr_png = generate_qr_png_bytes(upload_url, box_size=14, border=3)

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    width, height = A4

    navy = colors.HexColor("#0F172A")
    blue = colors.HexColor("#2563EB")
    slate = colors.HexColor("#475569")
    light_bg = colors.HexColor("#F8FAFC")
    border_col = colors.HexColor("#CBD5E1")

    # Background
    c.setFillColor(colors.white)
    c.rect(0, 0, width, height, fill=1, stroke=0)

    # Top Navy Header Band
    header_h = 46 * mm
    c.setFillColor(navy)
    c.rect(0, height - header_h, width, header_h, fill=1, stroke=0)

    # Brand pill
    c.setFillColor(blue)
    c.roundRect(18 * mm, height - 17 * mm, 44 * mm, 8 * mm, 4 * mm, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 10)
    c.drawCentredString(40 * mm, height - 14.3 * mm, "SMARTPRINTER")

    # Shop Name
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 24)
    c.drawString(18 * mm, height - 30 * mm, shop.name[:40])

    c.setFillColor(colors.HexColor("#CBD5E1"))
    c.setFont("Helvetica", 11)
    location_line = f"{shop.address[:65]} • {shop.city}, {shop.state}"
    c.drawString(18 * mm, height - 39 * mm, location_line)

    # Headline
    c.setFillColor(navy)
    c.setFont("Helvetica-Bold", 22)
    c.drawCentredString(width / 2, height - 63 * mm, "Scan to Upload & Print Instantly")

    c.setFillColor(slate)
    c.setFont("Helvetica", 12)
    c.drawCentredString(
        width / 2,
        height - 71 * mm,
        "No WhatsApp needed • No app installation • Secure private printing",
    )

    # QR Card Container
    card_w = 112 * mm
    card_h = 118 * mm
    card_x = (width - card_w) / 2
    card_y = height - 196 * mm
    c.setFillColor(light_bg)
    c.setStrokeColor(border_col)
    c.setLineWidth(1.2)
    c.roundRect(card_x, card_y, card_w, card_h, 6 * mm, fill=1, stroke=1)

    qr_size = 94 * mm
    qr_x = (width - qr_size) / 2
    qr_y = card_y + 16 * mm
    c.drawImage(ImageReader(io.BytesIO(qr_png)), qr_x, qr_y, width=qr_size, height=qr_size)

    c.setFillColor(blue)
    c.setFont("Helvetica-Bold", 10.5)
    c.drawCentredString(width / 2, card_y + 6 * mm, upload_url[:72])

    # 3-Step Guide Box
    steps_y = 48 * mm
    c.setFillColor(navy)
    c.setFont("Helvetica-Bold", 13)
    c.drawCentredString(width / 2, steps_y + 28 * mm, "How It Works")

    steps = [
        ("1. Scan QR", "Point your phone camera at the QR code above."),
        ("2. Upload & Configure", "Select PDF, DOCX, JPG or PNG, copies & colour."),
        ("3. Get Queue No.", "Show your queue number at the counter to collect."),
    ]
    col_w = (width - 36 * mm) / 3
    for idx, (title, desc) in enumerate(steps):
        bx = 18 * mm + idx * col_w
        c.setFillColor(light_bg)
        c.setStrokeColor(border_col)
        c.roundRect(bx + 2 * mm, steps_y, col_w - 4 * mm, 22 * mm, 3 * mm, fill=1, stroke=1)
        c.setFillColor(blue)
        c.setFont("Helvetica-Bold", 10.5)
        c.drawCentredString(bx + col_w / 2, steps_y + 14 * mm, title)
        c.setFillColor(slate)
        c.setFont("Helvetica", 8.5)
        # Wrap short line cleanly
        words = desc.split()
        mid = len(words) // 2
        c.drawCentredString(bx + col_w / 2, steps_y + 8.5 * mm, " ".join(words[:mid]))
        c.drawCentredString(bx + col_w / 2, steps_y + 4 * mm, " ".join(words[mid:]))

    # Pricing & Supported formats footer info
    if shop.settings:
        c.setFillColor(navy)
        c.setFont("Helvetica-Bold", 10)
        rates = (
            f"Rates: B&W {shop.settings.currency} {shop.settings.bw_price_per_page}/page   •   "
            f"Colour {shop.settings.currency} {shop.settings.color_price_per_page}/page   •   "
            f"Formats: {', '.join(ext.upper() for ext in shop.settings.accepted_file_types)}"
        )
        c.drawCentredString(width / 2, 32 * mm, rates)

    # Bottom footer
    c.setStrokeColor(border_col)
    c.line(18 * mm, 22 * mm, width - 18 * mm, 22 * mm)
    c.setFillColor(slate)
    c.setFont("Helvetica", 8.5)
    c.drawString(18 * mm, 14 * mm, "Documents are automatically deleted per shop privacy policy.")
    c.drawRightString(width - 18 * mm, 14 * mm, "Powered by SmartPrinter")

    c.showPage()
    c.save()
    return buf.getvalue()
