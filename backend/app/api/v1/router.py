from fastapi import APIRouter

from app.api.v1 import admin, auth, billing, public_portal, requests, shops, ws

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(shops.router)
api_router.include_router(public_portal.router)
api_router.include_router(requests.router)
api_router.include_router(billing.router)
api_router.include_router(admin.router)
api_router.include_router(ws.router)
