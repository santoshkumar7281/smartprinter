import logging
from typing import Any, Dict, List, Optional

import httpx

logger = logging.getLogger(__name__)


class DesktopApiError(Exception):
    def __init__(self, message: str, status_code: int = 0) -> None:
        super().__init__(message)
        self.status_code = status_code


class SmartPrinterApiClient:
    """Thread-safe HTTP client for SmartPrinter FastAPI backend with automatic JWT refresh."""

    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.access_token: Optional[str] = None
        self.refresh_token: Optional[str] = None
        self._client = httpx.Client(timeout=20.0)

    def set_base_url(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")

    def set_tokens(self, access: str, refresh: str) -> None:
        self.access_token = access
        self.refresh_token = refresh

    def clear_tokens(self) -> None:
        self.access_token = None
        self.refresh_token = None

    @property
    def api_prefix(self) -> str:
        return f"{self.base_url}/api/v1"

    def _headers(self, auth: bool = True) -> Dict[str, str]:
        h: Dict[str, str] = {"Accept": "application/json"}
        if auth and self.access_token:
            h["Authorization"] = f"Bearer {self.access_token}"
        return h

    def _try_refresh(self) -> bool:
        if not self.refresh_token:
            return False
        try:
            r = self._client.post(
                f"{self.api_prefix}/auth/refresh",
                json={"refresh_token": self.refresh_token},
            )
            if r.status_code == 200:
                data = r.json()
                self.access_token = data["access_token"]
                self.refresh_token = data["refresh_token"]
                return True
        except Exception as exc:
            logger.warning("Token refresh failed: %s", exc)
        return False

    def _request(
        self,
        method: str,
        path: str,
        *,
        auth: bool = True,
        json_body: Any = None,
        params: Optional[Dict[str, Any]] = None,
        expect_bytes: bool = False,
        retry_401: bool = True,
    ) -> Any:
        url = f"{self.api_prefix}{path}"
        try:
            resp = self._client.request(
                method,
                url,
                headers=self._headers(auth=auth),
                json=json_body,
                params=params,
            )
        except httpx.HTTPError as exc:
            raise DesktopApiError(f"Network connection failed: {exc}", status_code=0) from exc

        if resp.status_code == 401 and auth and retry_401 and self._try_refresh():
            return self._request(
                method,
                path,
                auth=auth,
                json_body=json_body,
                params=params,
                expect_bytes=expect_bytes,
                retry_401=False,
            )

        if resp.status_code >= 400:
            detail = f"API error ({resp.status_code})"
            try:
                body = resp.json()
                if isinstance(body.get("detail"), str):
                    detail = body["detail"]
            except Exception:
                pass
            raise DesktopApiError(detail, status_code=resp.status_code)

        if expect_bytes:
            return resp.content
        if resp.status_code == 204:
            return None
        return resp.json()

    # --- Auth ---

    def login(self, email: str, password: str) -> Dict[str, Any]:
        data = self._request("POST", "/auth/login", auth=False, json_body={"email": email, "password": password})
        self.set_tokens(data["access_token"], data["refresh_token"])
        return data

    def register_shop(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        data = self._request("POST", "/auth/register-shop", auth=False, json_body=payload)
        self.set_tokens(data["access_token"], data["refresh_token"])
        return data

    def verify_email(self, email: str, code: str) -> Dict[str, Any]:
        return self._request("POST", "/auth/verify-email", auth=False, json_body={"email": email, "code": code})

    def refresh_session(self, refresh_token: str) -> Dict[str, Any]:
        data = self._request("POST", "/auth/refresh", auth=False, json_body={"refresh_token": refresh_token})
        self.set_tokens(data["access_token"], data["refresh_token"])
        return data

    def logout(self) -> None:
        try:
            self._request("POST", "/auth/logout")
        except DesktopApiError:
            pass
        self.clear_tokens()

    def get_me(self) -> Dict[str, Any]:
        return self._request("GET", "/auth/me")

    # --- Shop & Printers ---

    def get_shop(self, shop_id: str) -> Dict[str, Any]:
        return self._request("GET", f"/shops/{shop_id}")

    def update_shop_settings(self, shop_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        return self._request("PATCH", f"/shops/{shop_id}/settings", json_body=payload)

    def sync_printers(self, shop_id: str, printers: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        return self._request("POST", f"/shops/{shop_id}/printers/sync", json_body={"printers": printers})

    def send_heartbeat(self, shop_id: str, printers: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
        body = {"printers": printers} if printers is not None else None
        return self._request("POST", f"/shops/{shop_id}/desktop-heartbeat", json_body=body)

    def get_dashboard_stats(self, shop_id: str) -> Dict[str, Any]:
        return self._request("GET", f"/shops/{shop_id}/dashboard")

    def get_analytics(self, shop_id: str) -> Dict[str, Any]:
        return self._request("GET", f"/shops/{shop_id}/analytics")

    # --- Queue & Printing ---

    def list_requests(
        self, shop_id: str, *, active_only: bool = False, status_filter: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        params: Dict[str, Any] = {}
        if active_only:
            params["active_only"] = "true"
        elif status_filter:
            params["status"] = status_filter
        return self._request("GET", f"/shops/{shop_id}/requests", params=params)

    def get_request(self, shop_id: str, request_id: str) -> Dict[str, Any]:
        return self._request("GET", f"/shops/{shop_id}/requests/{request_id}")

    def download_document_bytes(self, shop_id: str, request_id: str, document_id: str) -> bytes:
        return self._request(
            "GET",
            f"/shops/{shop_id}/requests/{request_id}/documents/{document_id}/download",
            expect_bytes=True,
        )

    def approve_request(
        self, shop_id: str, request_id: str, *, printer_id: Optional[str] = None, expected_version: Optional[int] = None
    ) -> Dict[str, Any]:
        return self._request(
            "POST",
            f"/shops/{shop_id}/requests/{request_id}/approve",
            json_body={"printer_id": printer_id, "expected_version": expected_version},
        )

    def reject_request(self, shop_id: str, request_id: str, reason: str) -> Dict[str, Any]:
        return self._request(
            "POST",
            f"/shops/{shop_id}/requests/{request_id}/reject",
            json_body={"reason": reason},
        )

    def cancel_request(self, shop_id: str, request_id: str) -> Dict[str, Any]:
        return self._request("POST", f"/shops/{shop_id}/requests/{request_id}/cancel")

    def retry_request(self, shop_id: str, request_id: str) -> Dict[str, Any]:
        return self._request("POST", f"/shops/{shop_id}/requests/{request_id}/retry")

    def create_print_job(self, shop_id: str, request_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        return self._request("POST", f"/shops/{shop_id}/requests/{request_id}/jobs", json_body=payload)

    def update_print_job(
        self, shop_id: str, request_id: str, job_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        return self._request(
            "PATCH",
            f"/shops/{shop_id}/requests/{request_id}/jobs/{job_id}",
            json_body=payload,
        )

    def record_payment(self, shop_id: str, request_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        return self._request("POST", f"/shops/{shop_id}/requests/{request_id}/payments", json_body=payload)

    # --- QR & Reports ---

    def download_qr_png(self, shop_id: str) -> bytes:
        return self._request("GET", f"/shops/{shop_id}/qr/png", expect_bytes=True)

    def download_qr_poster_pdf(self, shop_id: str) -> bytes:
        return self._request("GET", f"/shops/{shop_id}/qr/poster.pdf", expect_bytes=True)

    def export_csv(self, shop_id: str) -> bytes:
        return self._request("GET", f"/shops/{shop_id}/reports/export.csv", expect_bytes=True)

    def export_pdf(self, shop_id: str) -> bytes:
        return self._request("GET", f"/shops/{shop_id}/reports/export.pdf", expect_bytes=True)

    def close(self) -> None:
        self._client.close()
