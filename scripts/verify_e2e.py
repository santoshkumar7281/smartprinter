"""
End-to-End Live Verification Script for SmartPrinter Platform.

Starts a real Uvicorn FastAPI backend on an ephemeral port with a clean temporary DB,
verifies live REST + Customer QR Upload + Desktop API Client + Real Windows Print Spooler GDI Print
+ Billing Analytics + CSV/PDF Export + Platform Admin Health, then shuts down cleanly.
"""

import io
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "desktop"))

from app.api.client import SmartPrinterApiClient
from app.printing.windows_spooler import (
    PrintOptions,
    discover_windows_printers,
    monitor_spooler_job,
    print_document_to_windows_spooler,
)


def make_pdf() -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.drawString(72, 740, "SmartPrinter Live End-to-End Verification Page 1")
    c.showPage()
    c.drawString(72, 740, "SmartPrinter Live End-to-End Verification Page 2")
    c.showPage()
    c.save()
    return buf.getvalue()


def main() -> int:
    port = 8765
    base_url = f"http://127.0.0.1:{port}"
    backend_python = ROOT / "backend" / ".venv" / "Scripts" / "python.exe"

    with tempfile.TemporaryDirectory(prefix="sp_e2e_") as tmp:
        tmp_path = Path(tmp)
        env = dict(
            **{
                k: v
                for k, v in __import__("os").environ.items()
            },
            DATABASE_URL=f"sqlite:///{(tmp_path / 'e2e.db').as_posix()}",
            LOCAL_STORAGE_DIR=str(tmp_path / "storage"),
            APP_ENV="development",
            DEBUG="true",
        )

        proc = subprocess.Popen(
            [str(backend_python), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
            cwd=str(ROOT / "backend"),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        try:
            # Wait for live healthcheck
            ready = False
            for _ in range(30):
                try:
                    r = httpx.get(f"{base_url}/health", timeout=2.0)
                    if r.status_code == 200 and r.json().get("status") == "ok":
                        ready = True
                        break
                except Exception:
                    time.sleep(0.5)
            assert ready, "Live backend failed to start within 15 seconds."
            print("[OK] Live FastAPI backend healthy at", base_url)

            # 1. Desktop API client signs into seeded shop
            desk_api = SmartPrinterApiClient(base_url)
            login_res = desk_api.login("owner@apexprint.in", "DemoShop123!")
            shop_id = login_res["user"]["shops"][0]["shop_id"]
            shop_slug = login_res["user"]["shops"][0]["shop_slug"]
            print(f"[OK] Desktop signed in -> Shop '{shop_slug}' ({shop_id})")

            # 2. Discover real Windows printers and sync to live backend
            printers = discover_windows_printers()
            assert len(printers) >= 1, "No Windows printers detected."
            synced = desk_api.sync_printers(shop_id, [p.to_api_dict() for p in printers])
            print(f"[OK] Discovered & synced {len(synced)} Windows printer(s)")

            # 3. Customer uploads 2-page PDF via public QR portal endpoint
            pdf_bytes = make_pdf()
            up = httpx.post(
                f"{base_url}/api/v1/public/shops/{shop_slug}/requests",
                files=[("files", ("e2e_assignment.pdf", pdf_bytes, "application/pdf"))],
                data={
                    "options_json": json.dumps([{"copies": 2, "color_mode": "bw", "sides": "single", "paper_size": "A4"}]),
                    "customer_name": "E2E Customer",
                },
                timeout=15.0,
            )
            assert up.status_code == 201, up.text
            created = up.json()
            req_id = created["request_id"]
            doc_id = created["documents"][0]["id"]
            token = created["tracking_token"]
            print(f"[OK] Customer uploaded request {created['queue_number']} (Price: {created['currency']} {created['estimated_price']})")

            # 4. Desktop approves, downloads decrypted document, prints via Windows GDI
            approved = desk_api.approve_request(shop_id, req_id)
            assert approved["status"] == "APPROVED"
            downloaded = desk_api.download_document_bytes(shop_id, req_id, doc_id)
            assert downloaded == pdf_bytes

            pdf_printer = next((p for p in printers if "Microsoft Print to PDF" in p.system_name), printers[0])
            out_file = tmp_path / "e2e_printed.pdf"
            sub = print_document_to_windows_spooler(
                pdf_printer,
                downloaded,
                "pdf",
                PrintOptions(copies=1, color_mode="bw", sides="single", paper_size="A4"),
                job_title=f"SmartPrinter {created['queue_number']}",
                output_file=str(out_file) if "PDF" in pdf_printer.system_name else None,
            )
            assert sub.spooler_status == "SUBMITTED", sub.error_message
            job = desk_api.create_print_job(
                shop_id,
                req_id,
                {
                    "document_id": doc_id,
                    "printer_system_name": sub.printer_system_name,
                    "windows_spooler_job_id": sub.windows_spooler_job_id,
                    "spooler_status": sub.spooler_status,
                    "raw_spooler_state": sub.raw_spooler_state,
                    "capability_warnings": sub.capability_warnings,
                },
            )
            final_st, raw_st, _ = monitor_spooler_job(
                pdf_printer.system_name,
                sub.windows_spooler_job_id,
                timeout_seconds=10.0,
                output_file_expected=str(out_file) if "PDF" in pdf_printer.system_name else None,
            )
            desk_api.update_print_job(
                shop_id,
                req_id,
                job["id"],
                {"spooler_status": final_st, "raw_spooler_state": raw_st, "mark_request_completed": True},
            )
            print(f"[OK] Real Windows Spooler print verified: {final_st} ({raw_st})")

            # 5. Customer tracker reflects COMPLETED & Billing reflects revenue
            track = httpx.get(f"{base_url}/api/v1/public/track/{token}", timeout=5.0).json()
            assert track["status"] == "COMPLETED"
            dash = desk_api.get_dashboard_stats(shop_id)
            assert dash["completed_requests_today"] == 1
            assert float(dash["today_revenue"]) == 8.0
            assert desk_api.export_csv(shop_id).startswith(b"\xef\xbb\xbfQueue Number")
            assert desk_api.export_pdf(shop_id).startswith(b"%PDF-")
            assert desk_api.download_qr_poster_pdf(shop_id).startswith(b"%PDF-")
            print("[OK] Customer tracker, Dashboard KPIs, QR Poster PDF, and Billing CSV/PDF verified!")

            desk_api.close()
            print("\nALL LIVE END-TO-END CHECKS PASSED!")
            return 0
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()


if __name__ == "__main__":
    raise SystemExit(main())
