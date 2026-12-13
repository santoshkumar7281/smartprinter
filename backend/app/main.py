import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.middleware import SecurityHeadersMiddleware, configure_logging
from app.db.base import Base, utcnow
from app.db.seed import seed_platform_defaults
from app.db.session import SessionLocal, engine
from app.services.realtime import realtime_hub
from app.services.retention import retention_worker_loop
from app.storage.service import get_storage_backend

configure_logging()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    # Ensure schema exists in local dev / tests when Alembic isn't invoked separately
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_platform_defaults(db, create_dev_demo_shop=(not settings.is_production))
    finally:
        db.close()

    await realtime_hub.start()
    stop_event = asyncio.Event()
    retention_task = asyncio.create_task(retention_worker_loop(stop_event))
    logger.info("SmartPrinter API started in %s mode.", settings.app_env)

    try:
        yield
    finally:
        stop_event.set()
        retention_task.cancel()
        try:
            await retention_task
        except asyncio.CancelledError:
            pass
        await realtime_hub.stop()
        logger.info("SmartPrinter API shut down cleanly.")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="SmartPrinter API",
        version="1.0.0",
        description="Production QR-Based Smart Printing Management Platform API",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-CSRF-Token"],
    )

    @app.get("/health", tags=["System"])
    def health_check():
        db_ok = True
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
        except Exception:
            db_ok = False
        storage_ok = True
        try:
            get_storage_backend().exists("__health__")
        except Exception:
            storage_ok = False
        return {
            "status": "ok" if (db_ok and storage_ok) else "degraded",
            "service": "smartprinter-api",
            "environment": settings.app_env,
            "database": "ok" if db_ok else "error",
            "storage": "ok" if storage_ok else "error",
            "timestamp_utc": utcnow().isoformat(),
        }

    app.include_router(api_router, prefix=settings.api_v1_prefix)
    return app


app = create_app()
