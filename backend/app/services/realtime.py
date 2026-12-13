import asyncio
import json
import logging
from collections import defaultdict
from typing import Any, Dict, Optional, Set

from fastapi import WebSocket

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class RealtimeHub:
    """
    Manages authenticated WebSocket channels for:
    - Shop operators & Windows desktop clients (`shop:{shop_id}`)
    - Customer request status trackers (`track:{tracking_token}`)
    Supports Redis pub/sub fan-out automatically when REDIS_URL is configured.
    """

    def __init__(self) -> None:
        self._shop_sockets: Dict[str, Set[WebSocket]] = defaultdict(set)
        self._track_sockets: Dict[str, Set[WebSocket]] = defaultdict(set)
        self._lock = asyncio.Lock()
        self._redis = None
        self._pubsub_task: Optional[asyncio.Task] = None

    async def start(self) -> None:
        settings = get_settings()
        if not settings.redis_url:
            return
        try:
            import redis.asyncio as aioredis  # type: ignore

            self._redis = aioredis.from_url(settings.redis_url, decode_responses=True)
            await self._redis.ping()
            self._pubsub_task = asyncio.create_task(self._redis_listener())
            logger.info("RealtimeHub connected to Redis pub/sub.")
        except Exception as exc:
            logger.warning("Redis pub/sub unavailable, using in-process WebSocket hub: %s", exc)
            self._redis = None

    async def stop(self) -> None:
        if self._pubsub_task:
            self._pubsub_task.cancel()
            try:
                await self._pubsub_task
            except asyncio.CancelledError:
                pass
            self._pubsub_task = None
        if self._redis is not None:
            try:
                await self._redis.aclose()
            except Exception:
                pass
            self._redis = None

    async def _redis_listener(self) -> None:
        if self._redis is None:
            return
        pubsub = self._redis.pubsub()
        await pubsub.subscribe("smartprinter:events")
        try:
            async for message in pubsub.listen():
                if message.get("type") != "message":
                    continue
                try:
                    envelope = json.loads(message["data"])
                    channel_type = envelope.get("channel_type")
                    channel_id = envelope.get("channel_id")
                    payload = envelope.get("payload", {})
                    if channel_type == "shop" and channel_id:
                        await self._deliver_local_shop(channel_id, payload)
                    elif channel_type == "track" and channel_id:
                        await self._deliver_local_track(channel_id, payload)
                except Exception as exc:
                    logger.warning("Error handling Redis event: %s", exc)
        except asyncio.CancelledError:
            await pubsub.unsubscribe("smartprinter:events")
            raise

    async def connect_shop(self, shop_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._shop_sockets[shop_id].add(websocket)

    async def disconnect_shop(self, shop_id: str, websocket: WebSocket) -> None:
        async with self._lock:
            self._shop_sockets[shop_id].discard(websocket)
            if not self._shop_sockets[shop_id]:
                self._shop_sockets.pop(shop_id, None)

    async def connect_tracker(self, tracking_token: str, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._track_sockets[tracking_token].add(websocket)

    async def disconnect_tracker(self, tracking_token: str, websocket: WebSocket) -> None:
        async with self._lock:
            self._track_sockets[tracking_token].discard(websocket)
            if not self._track_sockets[tracking_token]:
                self._track_sockets.pop(tracking_token, None)

    async def _deliver_local_shop(self, shop_id: str, payload: Dict[str, Any]) -> None:
        async with self._lock:
            sockets = list(self._shop_sockets.get(shop_id, set()))
        dead = []
        for ws in sockets:
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            await self.disconnect_shop(shop_id, ws)

    async def _deliver_local_track(self, tracking_token: str, payload: Dict[str, Any]) -> None:
        async with self._lock:
            sockets = list(self._track_sockets.get(tracking_token, set()))
        dead = []
        for ws in sockets:
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            await self.disconnect_tracker(tracking_token, ws)

    async def broadcast_to_shop(self, shop_id: str, payload: Dict[str, Any]) -> None:
        if self._redis is not None:
            try:
                await self._redis.publish(
                    "smartprinter:events",
                    json.dumps({"channel_type": "shop", "channel_id": shop_id, "payload": payload}, default=str),
                )
                return
            except Exception as exc:
                logger.warning("Redis publish failed, falling back locally: %s", exc)
        await self._deliver_local_shop(shop_id, payload)

    async def broadcast_to_tracker(self, tracking_token: str, payload: Dict[str, Any]) -> None:
        if self._redis is not None:
            try:
                await self._redis.publish(
                    "smartprinter:events",
                    json.dumps(
                        {"channel_type": "track", "channel_id": tracking_token, "payload": payload},
                        default=str,
                    ),
                )
                return
            except Exception as exc:
                logger.warning("Redis publish failed, falling back locally: %s", exc)
        await self._deliver_local_track(tracking_token, payload)

    def counts(self) -> Dict[str, int]:
        return {
            "shop_connections": sum(len(s) for s in self._shop_sockets.values()),
            "customer_connections": sum(len(s) for s in self._track_sockets.values()),
        }


realtime_hub = RealtimeHub()
