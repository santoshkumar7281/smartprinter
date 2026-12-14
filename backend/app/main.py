import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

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
        seed_platform_defaults(
            db, create_dev_demo_shop=(not settings.is_production or settings.seed_demo_shop)
        )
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
        allow_headers=["Authorization", "Content-Type", "X-CSRF-Token", "X-Idempotency-Key"],
    )

    @app.exception_handler(SQLAlchemyError)
    async def sqlalchemy_exception_handler(_request: Request, exc: SQLAlchemyError):
        logger.exception("Database operation failed: %s", exc)
        return JSONResponse(
            status_code=503,
            content={"detail": "Database service temporarily unavailable. Please try again shortly."},
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, exc: Exception):
        logger.exception("Unhandled server exception: %s", exc)
        return JSONResponse(
            status_code=500,
            content={"detail": "Server temporarily unavailable. Please try again."},
        )

    @app.get("/health", tags=["System"])
    def health_check():
        db_ok = True
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
        except Exception as exc:
            logger.error("Health check database failure: %s", exc)
            db_ok = False
        storage_ok = True
        try:
            get_storage_backend().exists("__health__")
        except Exception as exc:
            logger.error("Health check storage failure: %s", exc)
            storage_ok = False
        healthy = db_ok and storage_ok
        payload = {
            "status": "ok" if healthy else "degraded",
            "service": "smartprinter-api",
            "environment": settings.app_env,
            "database": "ok" if db_ok else "error",
            "storage": "ok" if storage_ok else "error",
            "timestamp_utc": utcnow().isoformat(),
        }
        return JSONResponse(status_code=200 if healthy else 503, content=payload)

    app.include_router(api_router, prefix=settings.api_v1_prefix)

    # Optionally serve built React production bundle from same HTTPS origin (cloud single-service mode)
    if settings.static_web_dir:
        web_dir = Path(settings.static_web_dir).resolve()
        if web_dir.exists() and (web_dir / "index.html").exists():
            assets_dir = web_dir / "assets"
            if assets_dir.exists():
                app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

            @app.get("/{full_path:path}", include_in_schema=False)
            async def serve_spa(full_path: str):
                if full_path.startswith("api/") or full_path in ("api", "docs", "redoc", "openapi.json", "health"):
                    raise HTTPException(status_code=404, detail="Not found")
                candidate = (web_dir / full_path).resolve()
                if full_path and web_dir in candidate.parents and candidate.is_file():
                    return FileResponse(str(candidate))
                return FileResponse(str(web_dir / "index.html"))

    return app


app = create_app()
