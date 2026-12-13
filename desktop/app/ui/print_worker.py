import logging
from typing import Any, Dict, List, Optional

from PySide6.QtCore import QThread, Signal

from app.api.client import DesktopApiError, SmartPrinterApiClient
from app.printing.windows_spooler import (
    PrintOptions,
    PrinterInfo,
    monitor_spooler_job,
    print_document_to_windows_spooler,
)
from app.storage.local_cache import LocalQueueCache

logger = logging.getLogger(__name__)


class PrintExecutionWorker(QThread):
    """
    Executes the complete real printing pipeline on a background thread so the UI never freezes:
    1. Approve & lock request atomically on backend (prevents duplicate counter prints)
    2. Download decrypted bytes per document (in memory only)
    3. Guard against duplicate local prints via SQLite `duplicate_print_guard`
    4. Submit real Windows Print Spooler GDI job with DEVMODE settings
    5. Report SUBMITTED -> poll Windows Spooler -> report PROCESSING / COMPLETED / FAILED / STATUS_UNKNOWN
    """

    progress = Signal(str)
    finished_result = Signal(bool, str)

    def __init__(
        self,
        *,
        api: SmartPrinterApiClient,
        cache: LocalQueueCache,
        shop_id: str,
        request_data: Dict[str, Any],
        printer: PrinterInfo,
        printer_db_id: Optional[str] = None,
    ) -> None:
        super().__init__()
        self.api = api
        self.cache = cache
        self.shop_id = shop_id
        self.request_data = request_data
        self.printer = printer
        self.printer_db_id = printer_db_id

    def run(self) -> None:
        req_id = self.request_data["id"]
        queue_no = self.request_data["queue_number"]
        version = int(self.request_data.get("version", 1))
        status = self.request_data.get("status", "WAITING_APPROVAL")

        try:
            # Step 1: Atomically approve/lock if still waiting
            if status == "WAITING_APPROVAL":
                self.progress.emit(f"[{queue_no}] Approving and locking request...")
                updated = self.api.approve_request(
                    self.shop_id,
                    req_id,
                    printer_id=self.printer_db_id,
                    expected_version=version,
                )
                version = int(updated.get("version", version + 1))

            documents: List[Dict[str, Any]] = self.request_data.get("documents", [])
            if not documents:
                self.finished_result.emit(False, f"{queue_no} has no printable documents.")
                return

            all_succeeded = True
            unknown_count = 0
            last_error = ""

            for idx, doc in enumerate(documents):
                doc_id = doc["id"]
                doc_name = doc["original_filename"]
                is_last = idx == len(documents) - 1

                if doc.get("is_deleted"):
                    self.finished_result.emit(
                        False, f"Document '{doc_name}' was already purged by retention policy."
                    )
                    return

                if self.cache.is_document_already_printed(req_id, doc_id, version):
                    self.progress.emit(f"[{queue_no}] Skipping already-printed '{doc_name}' (duplicate guard).")
                    continue

                self.progress.emit(f"[{queue_no}] Downloading '{doc_name}' securely...")
                raw_bytes = self.api.download_document_bytes(self.shop_id, req_id, doc_id)

                opts = PrintOptions(
                    copies=int(doc.get("copies", 1)),
                    color_mode=doc.get("color_mode", "bw"),
                    sides=doc.get("sides", "single"),
                    paper_size=doc.get("paper_size", "A4"),
                    page_range=doc.get("page_range", "all"),
                    orientation=doc.get("orientation", "portrait"),
                )

                self.progress.emit(
                    f"[{queue_no}] Sending '{doc_name}' to '{self.printer.system_name}'..."
                )
                sub = print_document_to_windows_spooler(
                    self.printer,
                    raw_bytes,
                    doc.get("file_extension", "pdf"),
                    opts,
                    job_title=f"SmartPrinter {queue_no} - {doc_name}",
                )

                # Record submitted job on backend (or queue for offline sync if network fails)
                job_payload = {
                    "document_id": doc_id,
                    "printer_id": self.printer_db_id,
                    "printer_system_name": sub.printer_system_name,
                    "windows_spooler_job_id": sub.windows_spooler_job_id,
                    "spooler_status": sub.spooler_status,
                    "raw_spooler_state": sub.raw_spooler_state,
                    "capability_warnings": sub.capability_warnings,
                    "error_message": sub.error_message,
                }
                backend_job = None
                try:
                    backend_job = self.api.create_print_job(self.shop_id, req_id, job_payload)
                except DesktopApiError as exc:
                    logger.warning("Could not report job creation immediately; queued offline: %s", exc)
                    self.cache.enqueue_sync_action(self.shop_id, req_id, "create_job", job_payload)

                if sub.spooler_status == "FAILED":
                    all_succeeded = False
                    last_error = sub.error_message or "Spooler submission failed."
                    break

                # Mark local duplicate-print guard now that spooler accepted the job
                self.cache.mark_document_printed(
                    req_id, doc_id, version, self.printer.system_name, sub.windows_spooler_job_id
                )

                # Monitor real Windows Spooler status honestly
                self.progress.emit(
                    f"[{queue_no}] Monitoring Windows Spooler (Job ID: {sub.windows_spooler_job_id or 'N/A'})..."
                )

                def _on_prog(st: str, raw: str):
                    self.progress.emit(f"[{queue_no}] Spooler status: {st} ({raw})")
                    if backend_job:
                        try:
                            self.api.update_print_job(
                                self.shop_id,
                                req_id,
                                backend_job["id"],
                                {"spooler_status": st, "raw_spooler_state": raw},
                            )
                        except DesktopApiError:
                            pass

                final_status, raw_state, err_msg = monitor_spooler_job(
                    self.printer.system_name,
                    sub.windows_spooler_job_id,
                    timeout_seconds=18.0,
                    on_progress=_on_prog,
                )

                if final_status == "FAILED":
                    all_succeeded = False
                    last_error = err_msg or f"Printer error: {raw_state}"
                elif final_status == "STATUS_UNKNOWN":
                    unknown_count += 1

                update_payload = {
                    "spooler_status": final_status,
                    "raw_spooler_state": raw_state,
                    "error_message": err_msg,
                    "mark_request_completed": bool(
                        is_last and all_succeeded and final_status in ("COMPLETED", "STATUS_UNKNOWN")
                    ),
                }
                if backend_job:
                    try:
                        self.api.update_print_job(
                            self.shop_id, req_id, backend_job["id"], update_payload
                        )
                    except DesktopApiError as exc:
                        logger.warning("Offline while reporting job completion; queued sync: %s", exc)
                        self.cache.enqueue_sync_action(
                            self.shop_id,
                            req_id,
                            "update_job",
                            {"job_id": backend_job["id"], **update_payload},
                        )

                if not all_succeeded:
                    break

            if all_succeeded:
                if unknown_count > 0:
                    self.finished_result.emit(
                        True,
                        f"{queue_no} submitted to Windows Spooler (driver reported STATUS_UNKNOWN after spool exit — verify physical tray output).",
                    )
                else:
                    self.finished_result.emit(
                        True, f"{queue_no} printed and confirmed via Windows Print Spooler."
                    )
            else:
                self.finished_result.emit(False, f"{queue_no} printing failed: {last_error}")

        except DesktopApiError as exc:
            self.finished_result.emit(False, f"API Error for {queue_no}: {exc}")
        except Exception as exc:
            logger.exception("Unexpected error in PrintExecutionWorker: %s", exc)
            self.finished_result.emit(False, f"Unexpected print error for {queue_no}: {exc}")
