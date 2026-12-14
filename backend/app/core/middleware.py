import logging
import sys
import time
from collections import defaultdict, deque
from threading import Lock
from typing import Deque, Dict, Tuple

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import get_settings


def configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        handlers=[logging.StreamHandler(sys.stdout)],
    )


class InMemoryRateLimiter:
    """Thread-safe sliding window rate limiter (falls back cleanly when Redis is absent)."""

    def __init__(self) -> None:
        self._buckets: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, key: str, limit: int, window_seconds: int = 60) -> Tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            q = self._buckets[key]
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= limit:
                retry_after = max(1, int(window_seconds - (now - q[0])))
                return False, retry_after
            q.append(now)
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


rate_limiter = InMemoryRateLimiter()


class SecurityHeadersMiddleware:
    """
    Pure ASGI security & rate-limit middleware.
    Avoids BaseHTTPMiddleware request-body buffering so large multipart/form-data
    uploads (up to 25 MB per file) and WebSocket streams pass straight through cleanly.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        settings = get_settings()
        headers = Headers(scope=scope)
        path = scope.get("path", "")
        method = scope.get("method", "GET").upper()
        scheme = scope.get("scheme", "http")

        if settings.require_https and scheme != "https":
            forwarded = headers.get("x-forwarded-proto", "")
            if forwarded.lower() != "https" and path != "/health":
                response = JSONResponse(
                    status_code=400,
                    content={"detail": "HTTPS is required in production."},
                )
                await response(scope, receive, send)
                return

        if method != "OPTIONS" and not path.startswith("/health"):
            client = scope.get("client")
            forwarded_for = headers.get("x-forwarded-for", "")
            client_ip = forwarded_for.split(",")[0].strip() if forwarded_for else (
                client[0] if client else "unknown"
            )
            is_upload = ("/upload" in path) or ("/requests" in path and method == "POST")
            limit = (
                settings.upload_rate_limit_per_minute
                if is_upload
                else settings.rate_limit_requests_per_minute
            )
            bucket_key = f"{client_ip}:{'upload' if is_upload else 'api'}"
            allowed, retry_after = rate_limiter.check(bucket_key, limit=limit, window_seconds=60)
            if not allowed:
                response = JSONResponse(
                    status_code=429,
                    content={"detail": "Too many requests. Please wait a moment and try again."},
                    headers={"Retry-After": str(retry_after)},
                )
                await response(scope, receive, send)
                return

        async def send_with_security_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                resp_headers = MutableHeaders(scope=message)
                resp_headers["X-Content-Type-Options"] = "nosniff"
                resp_headers["X-Frame-Options"] = "DENY"
                resp_headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
                resp_headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
                if settings.is_production:
                    resp_headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
            await send(message)

        await self.app(scope, receive, send_with_security_headers)
