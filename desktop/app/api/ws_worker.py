import asyncio
import json
import logging
from typing import Callable, Optional

from PySide6.QtCore import QThread, Signal
import websockets

logger = logging.getLogger(__name__)


class ShopWebSocketWorker(QThread):
    """
    Persistent authenticated WebSocket worker with exponential backoff reconnect
    and periodic heartbeat pings so the desktop app always shows truthful Online/Offline state.
    """

    connection_changed = Signal(bool, str)
    request_created = Signal(dict)
    request_updated = Signal(dict)

    def __init__(
        self,
        base_http_url: str,
        shop_id: str,
        token_provider: Callable[[], Optional[str]],
    ) -> None:
        super().__init__()
        self.base_http_url = base_http_url.rstrip("/")
        self.shop_id = shop_id
        self.token_provider = token_provider
        self._running = True

    def stop(self) -> None:
        self._running = False

    def _ws_url(self, token: str) -> str:
        ws_base = self.base_http_url.replace("https://", "wss://").replace("http://", "ws://")
        return f"{ws_base}/api/v1/ws/shop/{self.shop_id}?token={token}&client=desktop"

    def run(self) -> None:
        asyncio.run(self._loop())

    async def _loop(self) -> None:
        backoff = 2.0
        while self._running:
            token = self.token_provider()
            if not token:
                self.connection_changed.emit(False, "Not signed in")
                await asyncio.sleep(2.0)
                continue

            url = self._ws_url(token)
            try:
                async with websockets.connect(url, ping_interval=20, ping_timeout=10) as ws:
                    backoff = 2.0
                    self.connection_changed.emit(True, "Connected (Live)")

                    async def _ping_task():
                        while self._running:
                            await asyncio.sleep(25)
                            try:
                                await ws.send(json.dumps({"type": "ping"}))
                            except Exception:
                                break

                    pinger = asyncio.create_task(_ping_task())
                    try:
                        while self._running:
                            try:
                                raw = await asyncio.wait_for(ws.recv(), timeout=2.0)
                            except asyncio.TimeoutError:
                                continue
                            msg = json.loads(raw)
                            event = msg.get("event")
                            data = msg.get("data") or {}
                            if event == "request.created":
                                self.request_created.emit(data)
                            elif event in (
                                "request.updated",
                                "request.approved",
                                "request.rejected",
                                "request.cancelled",
                                "request.printing",
                                "request.retried",
                            ):
                                self.request_updated.emit(data)
                    finally:
                        pinger.cancel()
            except Exception as exc:
                if self._running:
                    logger.warning("WebSocket disconnected (%s); retrying in %.0fs", exc, backoff)
                    self.connection_changed.emit(False, f"Offline — retrying in {int(backoff)}s")
                    slept = 0.0
                    while self._running and slept < backoff:
                        await asyncio.sleep(0.5)
                        slept += 0.5
                    backoff = min(backoff * 1.8, 30.0)

        self.connection_changed.emit(False, "Disconnected")
