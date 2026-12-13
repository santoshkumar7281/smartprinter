import io
import logging
import re
import socket
import struct
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from typing import List, Set, Tuple

from PIL import Image, UnidentifiedImageError
from pypdf import PdfReader

from app.core.config import get_settings

logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS = {"pdf", "docx", "jpg", "jpeg", "png"}

EXTENSION_TO_MIME = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
}


@dataclass
class ValidatedDocument:
    original_filename: str
    extension: str
    mime_type: str
    file_size_bytes: int
    page_count: int
    malware_scan_status: str


def sanitize_filename(filename: str) -> str:
    base = filename.replace("\\", "/").split("/")[-1].strip()
    base = re.sub(r"[^\w\.\-\s()]+", "_", base)
    base = re.sub(r"\s+", " ", base).strip()
    if not base:
        base = "document"
    return base[:200]


def detect_and_validate_magic_bytes(data: bytes, extension: str) -> Tuple[bool, str]:
    ext = extension.lower().lstrip(".")
    if ext == "pdf":
        if not data.startswith(b"%PDF-"):
            return False, "File does not have a valid PDF header."
        return True, EXTENSION_TO_MIME["pdf"]
    if ext == "png":
        if not data.startswith(b"\x89PNG\r\n\x1a\n"):
            return False, "File does not have a valid PNG signature."
        return True, EXTENSION_TO_MIME["png"]
    if ext in ("jpg", "jpeg"):
        if not data.startswith(b"\xff\xd8\xff"):
            return False, "File does not have a valid JPEG signature."
        return True, EXTENSION_TO_MIME["jpg"]
    if ext == "docx":
        if not data.startswith(b"PK\x03\x04"):
            return False, "File does not have a valid DOCX/ZIP signature."
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                names = set(zf.namelist())
                if "word/document.xml" not in names:
                    return False, "Archive is not a valid Word DOCX document."
        except zipfile.BadZipFile:
            return False, "Corrupted DOCX archive."
        return True, EXTENSION_TO_MIME["docx"]
    return False, f"Unsupported file type: .{ext}"


def scan_bytes_with_clamav(data: bytes) -> str:
    """Scan uploaded bytes with ClamAV clamd INSTREAM if CLAMAV_HOST is configured."""
    settings = get_settings()
    if not settings.clamav_host:
        return "skipped"
    try:
        with socket.create_connection((settings.clamav_host, settings.clamav_port), timeout=10) as sock:
            sock.sendall(b"zINSTREAM\0")
            chunk_size = 64 * 1024
            for offset in range(0, len(data), chunk_size):
                chunk = data[offset : offset + chunk_size]
                sock.sendall(struct.pack("!I", len(chunk)) + chunk)
            sock.sendall(struct.pack("!I", 0))
            response = sock.recv(4096).decode("utf-8", errors="replace").strip("\x00").strip()
            if "FOUND" in response:
                return "infected"
            if "OK" in response:
                return "clean"
            return "error"
    except OSError as exc:
        logger.warning("ClamAV scan unavailable (%s): %s", settings.clamav_host, exc)
        return "error"


def count_document_pages(data: bytes, extension: str) -> int:
    ext = extension.lower().lstrip(".")
    if ext == "pdf":
        try:
            reader = PdfReader(io.BytesIO(data))
            if reader.is_encrypted:
                try:
                    reader.decrypt("")
                except Exception as exc:
                    raise ValueError("Password-protected PDF files cannot be printed. Please upload an unlocked PDF.") from exc
            count = len(reader.pages)
            if count < 1:
                raise ValueError("PDF file contains no pages.")
            return count
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError(f"Unable to read PDF document: {exc}") from exc

    if ext in ("jpg", "jpeg", "png"):
        try:
            with Image.open(io.BytesIO(data)) as img:
                img.verify()
            return 1
        except (UnidentifiedImageError, OSError) as exc:
            raise ValueError(f"Corrupted or unreadable image file: {exc}") from exc

    if ext == "docx":
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                # 1) Prefer Microsoft Word cached page count if available in docProps/app.xml
                if "docProps/app.xml" in zf.namelist():
                    root = ET.fromstring(zf.read("docProps/app.xml"))
                    for elem in root.iter():
                        if elem.tag.endswith("Pages") and elem.text and elem.text.isdigit():
                            pages = int(elem.text)
                            if pages >= 1:
                                return pages
                # 2) Otherwise inspect word/document.xml for explicit page breaks and content volume
                doc_xml = zf.read("word/document.xml")
                doc_root = ET.fromstring(doc_xml)
                explicit_breaks = 0
                text_chars = 0
                for elem in doc_root.iter():
                    tag = elem.tag.split("}")[-1]
                    if tag == "lastRenderedPageBreak":
                        explicit_breaks += 1
                    elif tag == "br" and any(v == "page" for v in elem.attrib.values()):
                        explicit_breaks += 1
                    elif tag == "t" and elem.text:
                        text_chars += len(elem.text)
                estimated = max(1, explicit_breaks + 1, (text_chars // 2400) + 1)
                return min(estimated, 2000)
        except Exception as exc:
            raise ValueError(f"Unable to read DOCX file: {exc}") from exc

    raise ValueError(f"Unsupported extension: {ext}")


def parse_page_range(page_range: str, total_pages: int) -> List[int]:
    """Parse 'all' or expressions like '1-3, 5, 8-10' into sorted 1-based page numbers."""
    raw = (page_range or "all").strip().lower()
    if raw in ("", "all", "*"):
        return list(range(1, total_pages + 1))

    selected: Set[int] = set()
    parts = [p.strip() for p in raw.split(",") if p.strip()]
    if not parts:
        raise ValueError("Page range cannot be empty.")

    for part in parts:
        if "-" in part:
            bounds = part.split("-")
            if len(bounds) != 2 or not bounds[0].strip().isdigit() or not bounds[1].strip().isdigit():
                raise ValueError(f"Invalid page range segment: '{part}'. Use format like '1-3, 5'.")
            start = int(bounds[0].strip())
            end = int(bounds[1].strip())
            if start < 1 or end < start or end > total_pages:
                raise ValueError(
                    f"Page range '{part}' is out of bounds for a {total_pages}-page document."
                )
            selected.update(range(start, end + 1))
        else:
            if not part.isdigit():
                raise ValueError(f"Invalid page number: '{part}'.")
            page = int(part)
            if page < 1 or page > total_pages:
                raise ValueError(f"Page {page} is out of bounds for a {total_pages}-page document.")
            selected.add(page)

    if not selected:
        raise ValueError("No pages selected.")
    return sorted(selected)


def validate_uploaded_document(
    filename: str,
    data: bytes,
    allowed_extensions: List[str],
    max_size_mb: int,
) -> ValidatedDocument:
    clean_name = sanitize_filename(filename)
    if "." not in clean_name:
        raise ValueError("Uploaded file must have a valid file extension.")
    ext = clean_name.rsplit(".", 1)[-1].lower()

    allowed = {e.lower().lstrip(".") for e in allowed_extensions} & ALLOWED_EXTENSIONS
    if ext not in allowed:
        raise ValueError(
            f"File type '.{ext}' is not accepted by this shop. Allowed: {', '.join(sorted(allowed))}."
        )

    size_bytes = len(data)
    if size_bytes == 0:
        raise ValueError("Uploaded file is empty.")
    max_bytes = max_size_mb * 1024 * 1024
    if size_bytes > max_bytes:
        raise ValueError(f"File '{clean_name}' exceeds maximum size limit of {max_size_mb} MB.")

    valid_magic, mime_or_err = detect_and_validate_magic_bytes(data, ext)
    if not valid_magic:
        raise ValueError(mime_or_err)

    scan_status = scan_bytes_with_clamav(data)
    if scan_status == "infected":
        raise ValueError(f"File '{clean_name}' failed security malware scan and was rejected.")

    page_count = count_document_pages(data, ext)
    return ValidatedDocument(
        original_filename=clean_name,
        extension=ext,
        mime_type=mime_or_err,
        file_size_bytes=size_bytes,
        page_count=page_count,
        malware_scan_status=scan_status,
    )
