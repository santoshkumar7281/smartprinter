import json
import logging

import jwt
from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from app.core.security import decode_token
from app.db import session as db_session
from app.db.base import utcnow
from app.models.printing import PrintRequest
from app.models.shop import Shop, ShopEmployee
from app.models.user import User
from app.services.realtime import realtime_hub

logger = logging.getLogger(__name__)
router = APIRouter(tags=["WebSockets"])


@router.websocket("/ws/shop/{shop_id}")
async def shop_websocket(
    websocket: WebSocket,
    shop_id: str,
    token: str = Query(...),
    client: str = Query(default="web"),
):
    # Authenticate JWT and strictly enforce shop membership BEFORE accepting
    db = db_session.SessionLocal()
    try:
        try:
            payload = decode_token(token)
        except jwt.InvalidTokenError:
            await websocket.close(code=4401, reason="Invalid authentication token.")
            return

        if payload.get("type") != "access":
            await websocket.close(code=4401, reason="Invalid token type.")
            return

        user = db.get(User, payload.get("sub"))
        if user is None or not user.is_active or user.token_version != payload.get("tv"):
            await websocket.close(code=4401, reason="Session revoked.")
            return

        membership = (
            db.query(ShopEmployee)
            .filter(
                ShopEmployee.shop_id == shop_id,
                ShopEmployee.user_id == user.id,
                ShopEmployee.is_active.is_(True),
            )
            .first()
        )
        if membership is None:
            await websocket.close(code=4403, reason="Access denied to shop channel.")
            return

        if client == "desktop":
            shop = db.get(Shop, shop_id)
            if shop is not None:
                shop.desktop_last_seen_at = utcnow()
                db.commit()
    finally:
        db.close()

    await realtime_hub.connect_shop(shop_id, websocket)
    await websocket.send_json(
        {"event": "connected", "data": {"shop_id": shop_id, "client": client, "server_time": utcnow().isoformat()}}
    )
    try:
        while True:
            raw = await websocket.receive_text()
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                msg = {"type": raw}

            if msg.get("type") == "ping":
                if client == "desktop":
                    db_ping = db_session.SessionLocal()
                    try:
                        shop = db_ping.get(Shop, shop_id)
                        if shop is not None:
                            shop.desktop_last_seen_at = utcnow()
                            db_ping.commit()
                    finally:
                        db_ping.close()
                await websocket.send_json({"event": "pong", "data": {"server_time": utcnow().isoformat()}})
    except WebSocketDisconnect:
        pass
    finally:
        await realtime_hub.disconnect_shop(shop_id, websocket)


@router.websocket("/ws/track/{tracking_token}")
async def customer_tracking_websocket(websocket: WebSocket, tracking_token: str):
    db = db_session.SessionLocal()
    try:
        req = db.query(PrintRequest).filter(PrintRequest.tracking_token == tracking_token).first()
        if req is None:
            await websocket.close(code=4404, reason="Tracking token not found.")
            return
        initial_state = {
            "event": "connected",
            "data": {
                "queue_number": req.queue_number,
                "status": req.status,
                "rejection_reason": req.rejection_reason,
            },
        }
    finally:
        db.close()

    await realtime_hub.connect_tracker(tracking_token, websocket)
    await websocket.send_json(initial_state)
    try:
        while True:
            raw = await websocket.receive_text()
            if raw == "ping" or '"ping"' in raw:
                await websocket.send_json({"event": "pong"})
    except WebSocketDisconnect:
        pass
    finally:
        await realtime_hub.disconnect_tracker(tracking_token, websocket)
