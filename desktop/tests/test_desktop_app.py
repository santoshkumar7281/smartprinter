import io
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from docx import Document as DocxDocument
from PIL import Image
from reportlab.pdfgen import canvas

from app.printing.renderer import parse_page_range, render_document_pages
from app.printing.windows_spooler import (
    PrintOptions,
    PrinterInfo,
    check_capability_warnings,
    decode_job_status,
    decode_printer_status,
    discover_windows_printers,
    monitor_spooler_job,
    print_document_to_windows_spooler,
)
from app.storage.local_cache import LocalQueueCache, secure_wipe_file, write_secure_temp_file


def _make_pdf(pages: int = 3) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    for i in range(1, pages + 1):
        c.drawString(72, 740, f"SmartPrinter Desktop Print Verification Page {i}")
        c.showPage()
    c.save()
    return buf.getvalue()


def _make_docx() -> bytes:
    doc = DocxDocument()
    doc.add_heading("SmartPrinter DOCX Rendering Test", level=1)
    doc.add_paragraph("Verified pure-Python / Word / LibreOffice conversion pipeline.")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _make_png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (300, 200), (37, 99, 235)).save(buf, format="PNG")
    return buf.getvalue()


def test_real_windows_printer_discovery():
    printers = discover_windows_printers()
    assert isinstance(printers, list)
    assert len(printers) >= 1
    names = [p.system_name for p in printers]
    assert any("PDF" in n or "OneNote" in n or len(n) > 0 for n in names)
    for p in printers:
        assert p.name
        assert p.supported_paper_sizes


def test_capability_warnings_never_silently_ignore_unsupported_settings():
    mono_simplex_printer = PrinterInfo(
        name="HP LaserJet Mono",
        system_name="HP LaserJet Mono",
        is_online=False,
        status_text="Paper Out",
        supports_color=False,
        supports_duplex=False,
        supported_paper_sizes=["A4"],
        max_copies=10,
    )
    opts = PrintOptions(
        copies=15,
        color_mode="color",
        sides="double",
        paper_size="A3",
        page_range="all",
        orientation="portrait",
    )
    warnings = check_capability_warnings(mono_simplex_printer, opts)
    joined = " ".join(warnings)
    assert "Paper Out" in joined
    assert "COLOUR" in joined
    assert "DOUBLE-SIDED" in joined
    assert "A3" in joined
    assert "15 copies" in joined


def test_document_rendering_pdf_docx_png_and_page_ranges():
    assert parse_page_range("1-2, 4", 5) == [1, 2, 4]
    with pytest.raises(ValueError):
        parse_page_range("1-9", 3)

    pdf_res = render_document_pages(_make_pdf(4), "pdf", page_range="2-3", dpi=100)
    assert pdf_res.total_pages == 4
    assert pdf_res.selected_pages == [2, 3]
    assert len(pdf_res.images) == 2

    docx_res = render_document_pages(_make_docx(), "docx", page_range="all", dpi=100)
    assert len(docx_res.images) >= 1

    png_res = render_document_pages(_make_png(), "png", dpi=100, grayscale=True)
    assert len(png_res.images) == 1


def test_real_windows_gdi_print_submission_and_spooler_verification(tmp_path: Path):
    """
    Submits a genuine Windows GDI print job to Microsoft Print to PDF (with explicit output file)
    verifying DEVMODE configuration, page rendering, spooler submission, and real output creation!
    """
    printers = discover_windows_printers()
    pdf_printer = next((p for p in printers if "Microsoft Print to PDF" in p.system_name), None)
    if pdf_printer is None:
        pytest.skip("Microsoft Print to PDF driver not present on this host.")

    out_pdf = tmp_path / "spooler_verified_output.pdf"
    sub = print_document_to_windows_spooler(
        pdf_printer,
        _make_pdf(2),
        "pdf",
        PrintOptions(copies=1, color_mode="bw", sides="single", paper_size="A4", page_range="1-2"),
        job_title="SmartPrinter Automated Verification Job",
        output_file=str(out_pdf),
    )
    assert sub.spooler_status == "SUBMITTED", sub.error_message
    assert sub.pages_rendered == 2

    final_status, raw_state, err = monitor_spooler_job(
        pdf_printer.system_name,
        sub.windows_spooler_job_id,
        timeout_seconds=10.0,
        output_file_expected=str(out_pdf),
    )
    assert final_status == "COMPLETED", f"Got {final_status} ({raw_state}): {err}"
    assert out_pdf.exists() and out_pdf.stat().st_size > 100


def test_printer_error_handling_for_nonexistent_printer():
    bad_printer = PrinterInfo(name="MissingPrinter", system_name="NON_EXISTENT_PRINTER_XYZ_999")
    res = print_document_to_windows_spooler(
        bad_printer,
        _make_pdf(1),
        "pdf",
        PrintOptions(),
        job_title="Error Test",
    )
    assert res.spooler_status == "FAILED"
    assert res.error_message


def test_status_flag_decoding():
    online, txt = decode_printer_status(0x00000010 | 0x00000080)
    assert online is False
    assert "Paper Out" in txt and "Offline" in txt

    online_ok, txt_ok = decode_printer_status(0)
    assert online_ok is True and txt_ok == "Ready"

    assert "PRINTING" in decode_job_status(0x00000010)
    assert "PAPEROUT" in decode_job_status(0x00000040)


def test_offline_sqlite_cache_duplicate_guard_and_secure_wipe(tmp_path: Path):
    cache = LocalQueueCache(db_path=tmp_path / "offline.db")
    sample_reqs = [
        {
            "id": "req-1",
            "queue_number": "SP-2026-00001",
            "status": "WAITING_APPROVAL",
            "total_pages": 3,
            "total_copies": 1,
            "estimated_price": "6.00",
            "documents": [],
        }
    ]
    cache.upsert_requests("shop-1", sample_reqs)
    loaded = cache.get_cached_requests("shop-1", active_only=True)
    assert len(loaded) == 1
    assert loaded[0]["queue_number"] == "SP-2026-00001"

    # Offline pending sync action queue
    action_id = cache.enqueue_sync_action("shop-1", "req-1", "create_job", {"spooler_status": "SUBMITTED"})
    pending = cache.list_pending_sync_actions("shop-1")
    assert len(pending) == 1 and pending[0]["id"] == action_id
    cache.remove_sync_action(action_id)
    assert cache.list_pending_sync_actions("shop-1") == []

    # Duplicate print prevention
    assert cache.is_document_already_printed("req-1", "doc-1", 1) is False
    cache.mark_document_printed("req-1", "doc-1", 1, "HP LaserJet", 101)
    assert cache.is_document_already_printed("req-1", "doc-1", 1) is True
    # New retry version allows printing again
    assert cache.is_document_already_printed("req-1", "doc-1", 2) is False

    # Secure temp file wipe
    tmp_file = write_secure_temp_file(b"confidential customer pdf bytes", ".pdf")
    assert tmp_file.exists()
    secure_wipe_file(tmp_file)
    assert not tmp_file.exists()


def test_pyside6_notification_and_preview_widget(qtbot):
    from app.ui.preview_dialog import DocumentPreviewDialog

    dlg = DocumentPreviewDialog(
        queue_number="SP-2026-00077",
        filename="preview_test.pdf",
        file_extension="pdf",
        raw_bytes=_make_pdf(2),
        page_range="1-2",
        copies=2,
        color_mode="bw",
        sides="single",
        paper_size="A4",
        capability_warnings=["Test warning banner"],
    )
    qtbot.addWidget(dlg)
    assert "SP-2026-00077" in dlg.windowTitle()
    assert "Page 1" in dlg.page_lbl.text()
    dlg._next_page()
    assert "Page 2" in dlg.page_lbl.text()
    dlg._on_approve_and_print()
    assert dlg.print_requested is True
