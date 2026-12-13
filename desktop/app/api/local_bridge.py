import json
import logging
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Optional

from app.printing.windows_spooler import discover_windows_printers

logger = logging.getLogger(__name__)


class LocalPrinterBridgeServer:
    """
    Loopback-only HTTP helper (127.0.0.1:47891) allowing SmartPrinter Web Onboarding Step 3
    to detect locally installed Windows printers automatically when the desktop app is open.
    """

    def __init__(self, port: int = 47891) -> None:
        self.port = port
        self._server: Optional[HTTPServer] = None
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if self._server is not None:
            return

        class Handler(BaseHTTPRequestHandler):
            def _cors_headers(self):
                origin = self.headers.get("Origin", "")
                if origin.startswith("http://localhost:") or origin.startswith("http://127.0.0.1:"):
                    self.send_header("Access-Control-Allow-Origin", origin)
                else:
                    self.send_header("Access-Control-Allow-Origin", "http://localhost:5173")
                self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "Content-Type")

            def do_OPTIONS(self):
                self.send_response(204)
                self._cors_headers()
                self.end_headers()

            def do_GET(self):
                if self.path == "/printers":
                    try:
                        printers = [p.to_api_dict() for p in discover_windows_printers()]
                        payload = json.dumps({"status": "ok", "printers": printers}).encode("utf-8")
                        self.send_response(200)
                    except Exception as exc:
                        payload = json.dumps({"status": "error", "detail": str(exc)}).encode("utf-8")
                        self.send_response(500)
                elif self.path == "/health":
                    payload = json.dumps({"status": "ok", "service": "smartprinter-desktop-bridge"}).encode("utf-8")
                    self.send_response(200)
                else:
                    payload = b'{"detail":"Not found"}'
                    self.send_response(404)
                self._cors_headers()
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, format, *args):
                return

        try:
            self._server = HTTPServer(("127.0.0.1", self.port), Handler)
            self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
            self._thread.start()
            logger.info("Local printer discovery bridge listening on 127.0.0.1:%d", self.port)
        except OSError as exc:
            logger.warning("Local bridge could not bind port %d: %s", self.port, exc)
            self._server = None

    def stop(self) -> None:
        if self._server is not None:
            try:
                self._server.shutdown()
                self._server.server_close()
            except Exception:
                pass
            self._server = None
