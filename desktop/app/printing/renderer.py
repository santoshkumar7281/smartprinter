import io
import logging
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import List, Set

from PIL import Image, ImageOps
import pypdfium2 as pdfium

logger = logging.getLogger(__name__)


@dataclass
class RenderedPagesResult:
    total_pages: int
    selected_pages: List[int]
    images: List[Image.Image]
    renderer_used: str


def parse_page_range(page_range: str, total_pages: int) -> List[int]:
    raw = (page_range or "all").strip().lower()
    if raw in ("", "all", "*"):
        return list(range(1, total_pages + 1))

    selected: Set[int] = set()
    for part in [p.strip() for p in raw.split(",") if p.strip()]:
        if "-" in part:
            start_s, end_s = part.split("-", 1)
            start, end = int(start_s.strip()), int(end_s.strip())
            if start < 1 or end < start or end > total_pages:
                raise ValueError(f"Page range '{part}' invalid for {total_pages}-page document.")
            selected.update(range(start, end + 1))
        else:
            p = int(part)
            if p < 1 or p > total_pages:
                raise ValueError(f"Page {p} out of range (1..{total_pages}).")
            selected.add(p)
    if not selected:
        raise ValueError("No pages selected.")
    return sorted(selected)


def _convert_docx_with_libreoffice(docx_path: Path, out_dir: Path) -> Path | None:
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        for candidate in [
            Path(r"C:\Program Files\LibreOffice\program\soffice.exe"),
            Path(r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"),
        ]:
            if candidate.exists():
                soffice = str(candidate)
                break
    if not soffice:
        return None
    try:
        res = subprocess.run(
            [soffice, "--headless", "--convert-to", "pdf", "--outdir", str(out_dir), str(docx_path)],
            capture_output=True,
            timeout=45,
            check=False,
        )
        pdf_out = out_dir / f"{docx_path.stem}.pdf"
        if res.returncode == 0 and pdf_out.exists():
            return pdf_out
    except Exception as exc:
        logger.warning("LibreOffice DOCX conversion failed: %s", exc)
    return None


def _convert_docx_with_word_com(docx_path: Path, pdf_out: Path) -> Path | None:
    try:
        import pythoncom  # type: ignore
        import win32com.client  # type: ignore

        pythoncom.CoInitialize()
        word = None
        doc = None
        try:
            word = win32com.client.DispatchEx("Word.Application")
            word.Visible = False
            word.DisplayAlerts = 0
            doc = word.Documents.Open(str(docx_path.resolve()), ReadOnly=True)
            doc.SaveAs(str(pdf_out.resolve()), FileFormat=17)  # wdFormatPDF = 17
            return pdf_out if pdf_out.exists() else None
        finally:
            if doc is not None:
                doc.Close(False)
            if word is not None:
                word.Quit()
            pythoncom.CoUninitialize()
    except Exception:
        return None


def _convert_docx_pure_python(docx_bytes: bytes) -> bytes:
    """
    Pure-Python fallback DOCX->PDF renderer using python-docx + ReportLab
    so printing works reliably even when neither Word nor LibreOffice is installed.
    """
    from xml.sax.saxutils import escape

    from docx import Document as DocxDocument
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    doc = DocxDocument(io.BytesIO(docx_bytes))
    buf = io.BytesIO()
    pdf = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
    )
    styles = getSampleStyleSheet()
    story = []

    for para in doc.paragraphs:
        text = para.text.strip()
        if not text:
            story.append(Spacer(1, 3 * mm))
            continue
        style_name = (para.style.name or "").lower() if para.style else ""
        if "heading 1" in style_name or "title" in style_name:
            story.append(Paragraph(f"<b>{escape(text)}</b>", styles["Heading1"]))
        elif "heading 2" in style_name:
            story.append(Paragraph(f"<b>{escape(text)}</b>", styles["Heading2"]))
        elif "heading" in style_name:
            story.append(Paragraph(f"<b>{escape(text)}</b>", styles["Heading3"]))
        else:
            story.append(Paragraph(escape(text), styles["BodyText"]))
        story.append(Spacer(1, 2 * mm))

    for tbl in doc.tables:
        data = [[escape(cell.text.strip()) for cell in row.cells] for row in tbl.rows]
        if data:
            rl_table = Table(data)
            rl_table.setStyle(
                TableStyle(
                    [
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#94A3B8")),
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F1F5F9")),
                        ("PADDING", (0, 0), (-1, -1), 4),
                    ]
                )
            )
            story.append(rl_table)
            story.append(Spacer(1, 4 * mm))

    if not story:
        story.append(Paragraph("(Empty Document)", styles["Normal"]))

    pdf.build(story)
    return buf.getvalue()


def convert_docx_bytes_to_pdf(docx_bytes: bytes) -> tuple[bytes, str]:
    with tempfile.TemporaryDirectory(prefix="sp_docx_") as tmp:
        tmp_dir = Path(tmp)
        docx_path = tmp_dir / "input.docx"
        docx_path.write_bytes(docx_bytes)

        lo_pdf = _convert_docx_with_libreoffice(docx_path, tmp_dir)
        if lo_pdf is not None:
            return lo_pdf.read_bytes(), "libreoffice-pdf"

        word_pdf = _convert_docx_with_word_com(docx_path, tmp_dir / "word_out.pdf")
        if word_pdf is not None:
            return word_pdf.read_bytes(), "msword-com-pdf"

    return _convert_docx_pure_python(docx_bytes), "python-docx-reportlab"


def render_document_pages(
    raw_bytes: bytes,
    file_extension: str,
    *,
    page_range: str = "all",
    dpi: int = 150,
    grayscale: bool = False,
) -> RenderedPagesResult:
    ext = file_extension.lower().lstrip(".")

    if ext in ("jpg", "jpeg", "png"):
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img = ImageOps.exif_transpose(img)
            rgb = img.convert("L").convert("RGB") if grayscale else img.convert("RGB")
        selected = parse_page_range(page_range, 1)
        return RenderedPagesResult(
            total_pages=1,
            selected_pages=selected,
            images=[rgb],
            renderer_used="pillow-image",
        )

    renderer_used = "pypdfium2"
    pdf_bytes = raw_bytes
    if ext == "docx":
        pdf_bytes, conv = convert_docx_bytes_to_pdf(raw_bytes)
        renderer_used = f"{conv}+pypdfium2"
    elif ext != "pdf":
        raise ValueError(f"Unsupported document format for rendering: .{ext}")

    pdf = pdfium.PdfDocument(pdf_bytes)
    try:
        total_pages = len(pdf)
        if total_pages < 1:
            raise ValueError("PDF contains zero renderable pages.")
        selected = parse_page_range(page_range, total_pages)
        scale = dpi / 72.0
        images: List[Image.Image] = []
        for page_num in selected:
            page = pdf[page_num - 1]
            bitmap = page.render(scale=scale)
            pil_img = bitmap.to_pil()
            if grayscale:
                pil_img = pil_img.convert("L").convert("RGB")
            else:
                pil_img = pil_img.convert("RGB")
            images.append(pil_img)
            page.close()
        return RenderedPagesResult(
            total_pages=total_pages,
            selected_pages=selected,
            images=images,
            renderer_used=renderer_used,
        )
    finally:
        pdf.close()
