import logging
import time
from dataclasses import asdict, dataclass, field
from typing import Any, Callable, Dict, List, Optional

from PIL import Image, ImageWin

from app.printing.renderer import render_document_pages

logger = logging.getLogger(__name__)

# Windows DeviceCapabilities indices (wingdi.h)
DC_PAPERS = 2
DC_PAPERNAMES = 16
DC_COPIES = 18
DC_DUPLEX = 7
DC_ORIENTATION = 17
DC_COLORDEVICE = 32

# Windows DEVMODE paper size IDs (wingdi.h)
PAPER_NAME_TO_DMPAPER = {
    "LETTER": 1,
    "LEGAL": 5,
    "A3": 8,
    "A4": 9,
    "A5": 11,
}
DMPAPER_TO_NAME = {v: k for k, v in PAPER_NAME_TO_DMPAPER.items()}

# Windows DEVMODE field bitmasks
DM_ORIENTATION = 0x00000001
DM_PAPERSIZE = 0x00000002
DM_COPIES = 0x00000100
DM_COLOR = 0x00000800
DM_DUPLEX = 0x00001000

DMORIENT_PORTRAIT = 1
DMORIENT_LANDSCAPE = 2
DMCOLOR_MONOCHROME = 1
DMCOLOR_COLOR = 2
DMDUP_SIMPLEX = 1
DMDUP_VERTICAL = 2
DMDUP_HORIZONTAL = 3

# Printer status flags
PRINTER_STATUS_FLAGS = [
    (0x00000001, "Paused"),
    (0x00000002, "Error"),
    (0x00000008, "Paper Jam"),
    (0x00000010, "Paper Out"),
    (0x00000020, "Manual Feed Required"),
    (0x00000040, "Paper Problem"),
    (0x00000080, "Offline"),
    (0x00000200, "Busy"),
    (0x00000400, "Printing"),
    (0x00000800, "Output Bin Full"),
    (0x00001000, "Not Available"),
    (0x00020000, "Toner Low"),
    (0x00040000, "No Toner"),
    (0x00100000, "User Intervention Required"),
    (0x00400000, "Door Open"),
]

# Spooler Job status flags (winspool.h)
JOB_STATUS_PAUSED = 0x00000001
JOB_STATUS_ERROR = 0x00000002
JOB_STATUS_DELETING = 0x00000004
JOB_STATUS_SPOOLING = 0x00000008
JOB_STATUS_PRINTING = 0x00000010
JOB_STATUS_OFFLINE = 0x00000020
JOB_STATUS_PAPEROUT = 0x00000040
JOB_STATUS_PRINTED = 0x00000080
JOB_STATUS_DELETED = 0x00000100
JOB_STATUS_BLOCKED_DEVQ = 0x00000200
JOB_STATUS_USER_INTERVENTION = 0x00000400
JOB_STATUS_COMPLETE = 0x00001000

JOB_ERROR_MASK = (
    JOB_STATUS_ERROR
    | JOB_STATUS_OFFLINE
    | JOB_STATUS_PAPEROUT
    | JOB_STATUS_BLOCKED_DEVQ
    | JOB_STATUS_USER_INTERVENTION
)


@dataclass
class PrinterInfo:
    name: str
    system_name: str
    driver_name: str = ""
    port_name: str = ""
    is_default: bool = False
    is_online: bool = True
    status_text: str = "Ready"
    supports_color: bool = True
    supports_duplex: bool = False
    supported_paper_sizes: List[str] = field(default_factory=lambda: ["A4"])
    default_paper_size: str = "A4"
    max_copies: int = 99
    capabilities_json: Dict[str, Any] = field(default_factory=dict)

    def to_api_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class PrintOptions:
    copies: int = 1
    color_mode: str = "bw"  # bw | color
    sides: str = "single"  # single | double
    paper_size: str = "A4"
    page_range: str = "all"
    orientation: str = "portrait"  # portrait | landscape


@dataclass
class SpoolerJobSubmission:
    printer_system_name: str
    windows_spooler_job_id: Optional[int]
    spooler_status: str  # SUBMITTED | PROCESSING | COMPLETED | FAILED | STATUS_UNKNOWN
    raw_spooler_state: str
    capability_warnings: List[str] = field(default_factory=list)
    error_message: Optional[str] = None
    pages_rendered: int = 0
    renderer_used: str = ""


def decode_printer_status(status_bits: int, attributes: int = 0) -> tuple[bool, str]:
    PRINTER_ATTRIBUTE_WORK_OFFLINE = 0x00000400
    labels: List[str] = []
    if attributes & PRINTER_ATTRIBUTE_WORK_OFFLINE:
        labels.append("Offline")
    for mask, text in PRINTER_STATUS_FLAGS:
        if status_bits & mask and text not in labels:
            labels.append(text)
    if not labels:
        return True, "Ready"
    blocking = {"Offline", "Error", "Paper Jam", "Paper Out", "No Toner", "Door Open", "Not Available"}
    is_online = not any(lbl in blocking for lbl in labels)
    return is_online, ", ".join(labels)


def decode_job_status(status_bits: int) -> str:
    flags = []
    pairs = [
        (JOB_STATUS_SPOOLING, "SPOOLING"),
        (JOB_STATUS_PRINTING, "PRINTING"),
        (JOB_STATUS_PRINTED, "PRINTED"),
        (JOB_STATUS_COMPLETE, "COMPLETE"),
        (JOB_STATUS_PAUSED, "PAUSED"),
        (JOB_STATUS_DELETING, "DELETING"),
        (JOB_STATUS_DELETED, "DELETED"),
        (JOB_STATUS_ERROR, "ERROR"),
        (JOB_STATUS_PAPEROUT, "PAPEROUT"),
        (JOB_STATUS_OFFLINE, "OFFLINE"),
        (JOB_STATUS_BLOCKED_DEVQ, "BLOCKED"),
        (JOB_STATUS_USER_INTERVENTION, "USER_INTERVENTION"),
    ]
    for mask, name in pairs:
        if status_bits & mask:
            flags.append(name)
    return "|".join(flags) if flags else "QUEUED"


def _probe_driver_capabilities(printer_name: str, port_name: str) -> Dict[str, Any]:
    """Query real Windows printer driver capabilities via DeviceCapabilities."""
    import win32print  # type: ignore

    co_inited = False
    try:
        import pythoncom  # type: ignore

        pythoncom.CoInitialize()
        co_inited = True
    except Exception:
        pass

    caps: Dict[str, Any] = {
        "supports_color": True,
        "supports_duplex": False,
        "max_copies": 99,
        "supported_paper_sizes": ["A4"],
        "supports_landscape": True,
        "driver_queried": False,
    }
    try:
        color_val = win32print.DeviceCapabilities(printer_name, port_name, DC_COLORDEVICE)
        if color_val is not None and color_val >= 0:
            caps["supports_color"] = bool(color_val)
        duplex_val = win32print.DeviceCapabilities(printer_name, port_name, DC_DUPLEX)
        if duplex_val is not None and duplex_val >= 0:
            caps["supports_duplex"] = bool(duplex_val)
        copies_val = win32print.DeviceCapabilities(printer_name, port_name, DC_COPIES)
        if isinstance(copies_val, int) and copies_val >= 1:
            caps["max_copies"] = min(copies_val, 999)
        orient_val = win32print.DeviceCapabilities(printer_name, port_name, DC_ORIENTATION)
        if isinstance(orient_val, int) and orient_val >= 0:
            caps["supports_landscape"] = orient_val in (90, 270)

        paper_ids = win32print.DeviceCapabilities(printer_name, port_name, DC_PAPERS)
        if isinstance(paper_ids, (list, tuple)):
            found = []
            for pid in paper_ids:
                name = DMPAPER_TO_NAME.get(pid)
                if name and name not in found:
                    found.append(name)
            if found:
                caps["supported_paper_sizes"] = found
        caps["driver_queried"] = True
    except Exception as exc:
        logger.debug("DeviceCapabilities partial/unavailable for '%s': %s", printer_name, exc)
    finally:
        if co_inited:
            try:
                import pythoncom  # type: ignore

                pythoncom.CoUninitialize()
            except Exception:
                pass
    return caps


def discover_windows_printers() -> List[PrinterInfo]:
    """Enumerate all locally installed USB and network Windows printers with live status & capabilities."""
    import win32print  # type: ignore

    try:
        default_name = win32print.GetDefaultPrinter()
    except Exception:
        default_name = ""

    flags = win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
    raw_printers = win32print.EnumPrinters(flags, None, 2)
    discovered: List[PrinterInfo] = []

    for p in raw_printers:
        sys_name = p.get("pPrinterName") or ""
        if not sys_name:
            continue
        driver = p.get("pDriverName") or ""
        port = p.get("pPortName") or ""
        status_bits = int(p.get("Status") or 0)
        attributes = int(p.get("Attributes") or 0)
        is_online, status_text = decode_printer_status(status_bits, attributes)

        caps = _probe_driver_capabilities(sys_name, port)
        supported_papers = caps["supported_paper_sizes"]
        default_paper = "A4" if "A4" in supported_papers else supported_papers[0]

        discovered.append(
            PrinterInfo(
                name=sys_name,
                system_name=sys_name,
                driver_name=driver,
                port_name=port,
                is_default=(sys_name == default_name),
                is_online=is_online,
                status_text=status_text,
                supports_color=caps["supports_color"],
                supports_duplex=caps["supports_duplex"],
                supported_paper_sizes=supported_papers,
                default_paper_size=default_paper,
                max_copies=caps["max_copies"],
                capabilities_json=caps,
            )
        )

    discovered.sort(key=lambda x: (not x.is_default, x.name.lower()))
    return discovered


def check_capability_warnings(printer: PrinterInfo, options: PrintOptions) -> List[str]:
    """
    Never silently ignore unsupported settings. Explicitly compare requested customer
    print options against the Windows printer driver's reported capabilities.
    """
    warnings: List[str] = []
    if not printer.is_online:
        warnings.append(
            f"Printer '{printer.system_name}' currently reports status '{printer.status_text}'."
        )
    if options.color_mode.lower() == "color" and not printer.supports_color:
        warnings.append(
            f"Requested COLOUR printing, but '{printer.system_name}' driver reports monochrome-only support."
        )
    if options.sides.lower() == "double" and not printer.supports_duplex:
        warnings.append(
            f"Requested DOUBLE-SIDED (duplex) printing, but '{printer.system_name}' does not report automatic duplex capability."
        )
    requested_paper = options.paper_size.upper()
    supported_upper = {s.upper() for s in (printer.supported_paper_sizes or [])}
    if supported_upper and requested_paper not in supported_upper:
        warnings.append(
            f"Requested paper size '{requested_paper}' is not listed among '{printer.system_name}' supported sizes ({', '.join(sorted(supported_upper))})."
        )
    if options.copies > printer.max_copies:
        warnings.append(
            f"Requested {options.copies} copies, exceeding driver max single-job copies ({printer.max_copies}); software collation will be used."
        )
    return warnings


def _find_latest_spooler_job_id(printer_name: str, doc_title: str) -> Optional[int]:
    import win32print  # type: ignore

    hprinter = None
    try:
        hprinter = win32print.OpenPrinter(printer_name)
        jobs = win32print.EnumJobs(hprinter, 0, 50, 1)
        for job in reversed(jobs):
            if (job.get("pDocument") or "") == doc_title:
                return int(job["JobId"])
        if jobs:
            return int(jobs[-1]["JobId"])
    except Exception:
        pass
    finally:
        if hprinter:
            win32print.ClosePrinter(hprinter)
    return None


def print_document_to_windows_spooler(
    printer: PrinterInfo,
    raw_bytes: bytes,
    file_extension: str,
    options: PrintOptions,
    *,
    job_title: str,
    output_file: Optional[str] = None,
) -> SpoolerJobSubmission:
    """
    Submit a real print job to the Windows Print Spooler via GDI + DEVMODE.
    Does NOT fake completion: returns `SUBMITTED` with real Windows spooler JobId
    (or `FAILED` on spooler/driver error), ready for `monitor_spooler_job`.
    """
    import win32gui  # type: ignore
    import win32print  # type: ignore
    import win32ui  # type: ignore

    warnings = check_capability_warnings(printer, options)
    grayscale = options.color_mode.lower() != "color" or not printer.supports_color

    try:
        rendered = render_document_pages(
            raw_bytes,
            file_extension,
            page_range=options.page_range,
            dpi=200,
            grayscale=grayscale,
        )
    except Exception as exc:
        return SpoolerJobSubmission(
            printer_system_name=printer.system_name,
            windows_spooler_job_id=None,
            spooler_status="FAILED",
            raw_spooler_state="RENDER_ERROR",
            capability_warnings=warnings,
            error_message=f"Failed to render document for printing: {exc}",
        )

    hprinter = None
    hdc = None
    dc = None
    try:
        hprinter = win32print.OpenPrinter(printer.system_name)
        pinfo = win32print.GetPrinter(hprinter, 2)
        devmode = pinfo["pDevMode"]

        if devmode is not None:
            # Configure DEVMODE explicitly for driver-supported features
            driver_copies = min(max(1, options.copies), printer.max_copies)
            extra_software_loops = 1
            if options.copies > printer.max_copies:
                driver_copies = 1
                extra_software_loops = options.copies

            devmode.Fields |= DM_COPIES | DM_COLOR | DM_DUPLEX | DM_ORIENTATION
            devmode.Copies = driver_copies
            devmode.Color = DMCOLOR_COLOR if (options.color_mode.lower() == "color" and printer.supports_color) else DMCOLOR_MONOCHROME
            devmode.Duplex = DMDUP_VERTICAL if (options.sides.lower() == "double" and printer.supports_duplex) else DMDUP_SIMPLEX
            devmode.Orientation = (
                DMORIENT_LANDSCAPE if options.orientation.lower() == "landscape" else DMORIENT_PORTRAIT
            )
            paper_id = PAPER_NAME_TO_DMPAPER.get(options.paper_size.upper())
            if paper_id is not None:
                devmode.Fields |= DM_PAPERSIZE
                devmode.PaperSize = paper_id

            try:
                # Validate modified DEVMODE against the printer driver
                win32print.DocumentProperties(
                    0,
                    hprinter,
                    printer.system_name,
                    devmode,
                    devmode,
                    win32print.DM_IN_BUFFER | win32print.DM_OUT_BUFFER,
                )
            except Exception as dm_exc:
                warnings.append(f"Driver rejected some DEVMODE adjustments: {dm_exc}")
        else:
            extra_software_loops = options.copies

        hdc = win32gui.CreateDC("WINSPOOL", printer.system_name, devmode)
        dc = win32ui.CreateDCFromHandle(hdc)

        printable_w = dc.GetDeviceCaps(8)   # HORZRES
        printable_h = dc.GetDeviceCaps(10)  # VERTRES
        if printable_w <= 0 or printable_h <= 0:
            raise RuntimeError("Printer returned invalid printable area dimensions.")

        if output_file:
            dc.StartDoc(job_title, output_file)
        else:
            dc.StartDoc(job_title)

        spooler_job_id = _find_latest_spooler_job_id(printer.system_name, job_title)

        for _ in range(extra_software_loops):
            for page_img in rendered.images:
                img = page_img
                # Auto-orient image if landscape was requested on a portrait page canvas
                if options.orientation.lower() == "landscape" and printable_h > printable_w and img.height > img.width:
                    img = img.rotate(90, expand=True)

                dc.StartPage()
                scale = min(printable_w / img.width, printable_h / img.height)
                draw_w = max(1, int(img.width * scale))
                draw_h = max(1, int(img.height * scale))
                x0 = (printable_w - draw_w) // 2
                y0 = (printable_h - draw_h) // 2

                dib = ImageWin.Dib(img)
                dib.draw(dc.GetHandleOutput(), (x0, y0, x0 + draw_w, y0 + draw_h))
                dc.EndPage()

        dc.EndDoc()

        if spooler_job_id is None:
            spooler_job_id = _find_latest_spooler_job_id(printer.system_name, job_title)

        return SpoolerJobSubmission(
            printer_system_name=printer.system_name,
            windows_spooler_job_id=spooler_job_id,
            spooler_status="SUBMITTED",
            raw_spooler_state="SUBMITTED_TO_SPOOLER",
            capability_warnings=warnings,
            pages_rendered=len(rendered.images),
            renderer_used=rendered.renderer_used,
        )
    except Exception as exc:
        logger.exception("Windows GDI print submission failed for '%s': %s", printer.system_name, exc)
        return SpoolerJobSubmission(
            printer_system_name=printer.system_name,
            windows_spooler_job_id=None,
            spooler_status="FAILED",
            raw_spooler_state="SPOOLER_SUBMIT_ERROR",
            capability_warnings=warnings,
            error_message=str(exc),
        )
    finally:
        if dc is not None:
            try:
                dc.DeleteDC()
            except Exception:
                pass
        elif hdc is not None:
            try:
                win32gui.DeleteDC(hdc)
            except Exception:
                pass
        if hprinter is not None:
            try:
                win32print.ClosePrinter(hprinter)
            except Exception:
                pass


def monitor_spooler_job(
    printer_system_name: str,
    spooler_job_id: Optional[int],
    *,
    timeout_seconds: float = 20.0,
    poll_interval: float = 0.5,
    on_progress: Optional[Callable[[str, str], None]] = None,
    output_file_expected: Optional[str] = None,
) -> tuple[str, str, Optional[str]]:
    """
    Track a submitted Windows Print Spooler job honestly without pretending submission == completion.
    Returns (spooler_status, raw_spooler_state, error_message).
    """
    import win32print  # type: ignore
    from pathlib import Path

    if spooler_job_id is None:
        # If printing to an explicit PDF output file, check if the driver wrote non-empty output
        if output_file_expected and Path(output_file_expected).exists() and Path(output_file_expected).stat().st_size > 0:
            return "COMPLETED", "DRIVER_FILE_WRITTEN", None
        return (
            "STATUS_UNKNOWN",
            "SPOOLER_JOB_ID_UNAVAILABLE",
            "Job was submitted to Windows Spooler, but driver did not expose a trackable Job ID.",
        )

    saw_processing = False
    deadline = time.monotonic() + timeout_seconds
    last_raw = "QUEUED"

    while time.monotonic() < deadline:
        hprinter = None
        try:
            hprinter = win32print.OpenPrinter(printer_system_name)
            try:
                info = win32print.GetJob(hprinter, spooler_job_id, 1)
            except Exception:
                # Job exited the Windows spooler queue
                if output_file_expected and Path(output_file_expected).exists() and Path(output_file_expected).stat().st_size > 0:
                    return "COMPLETED", "SPOOLER_EXITED_FILE_VERIFIED", None
                if saw_processing:
                    return "COMPLETED", "SPOOLER_EXITED_AFTER_PRINTING", None
                return (
                    "STATUS_UNKNOWN",
                    "SPOOLER_EXITED_WITHOUT_COMPLETION_SIGNAL",
                    "Job left the Windows print spooler before a completion flag was reported. Verify physical output on printer.",
                )

            status_bits = int(info.get("Status") or 0)
            last_raw = decode_job_status(status_bits)

            if status_bits & JOB_ERROR_MASK:
                return "FAILED", last_raw, f"Windows Print Spooler reported error state: {last_raw}"

            if status_bits & (JOB_STATUS_PRINTED | JOB_STATUS_COMPLETE):
                return "COMPLETED", last_raw, None

            if status_bits & (JOB_STATUS_SPOOLING | JOB_STATUS_PRINTING):
                if not saw_processing:
                    saw_processing = True
                    if on_progress:
                        on_progress("PROCESSING", last_raw)
            elif status_bits & (JOB_STATUS_DELETING | JOB_STATUS_DELETED):
                if saw_processing:
                    return "COMPLETED", last_raw, None
                return "CANCELLED", last_raw, "Job was cancelled/deleted in the Windows spooler."
        except Exception as exc:
            return "STATUS_UNKNOWN", "SPOOLER_QUERY_ERROR", str(exc)
        finally:
            if hprinter is not None:
                try:
                    win32print.ClosePrinter(hprinter)
                except Exception:
                    pass

        time.sleep(poll_interval)

    return (
        "PROCESSING" if saw_processing else "STATUS_UNKNOWN",
        f"MONITOR_TIMEOUT:{last_raw}",
        "Spooler job is still active or driver did not signal completion within the polling window.",
    )
