import io
import os
import tempfile
from pathlib import Path

import pytest
from docx import Document as DocxDocument
from fastapi.testclient import TestClient
from PIL import Image
from reportlab.pdfgen import canvas
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.core.middleware import rate_limiter
from app.db import session as db_session
from app.db.base import Base
from app.db.seed import seed_platform_defaults
from app.main import create_app


def make_sample_pdf_bytes(num_pages: int = 3) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    for i in range(1, num_pages + 1):
        c.drawString(72, 750, f"SmartPrinter Test PDF Page {i} of {num_pages}")
        c.showPage()
    c.save()
    return buf.getvalue()


def make_sample_png_bytes() -> bytes:
    buf = io.BytesIO()
    img = Image.new("RGB", (200, 120), color=(37, 99, 235))
    img.save(buf, format="PNG")
    return buf.getvalue()


def make_sample_docx_bytes(text: str = "SmartPrinter DOCX printing test content.") -> bytes:
    doc = DocxDocument()
    doc.add_heading("SmartPrinter Test Document", level=1)
    doc.add_paragraph(text)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


@pytest.fixture()
def client(tmp_path: Path, monkeypatch):
    db_file = tmp_path / "test_smartprinter.db"
    storage_dir = tmp_path / "storage"
    storage_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("LOCAL_STORAGE_DIR", str(storage_dir))
    monkeypatch.setenv("APP_ENV", "testing")
    monkeypatch.setenv("DEBUG", "true")
    monkeypatch.setenv("RATE_LIMIT_REQUESTS_PER_MINUTE", "10000")
    monkeypatch.setenv("UPLOAD_RATE_LIMIT_PER_MINUTE", "10000")
    get_settings.cache_clear()
    rate_limiter.reset()

    test_engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False, "timeout": 30},
        future=True,
    )

    @event.listens_for(test_engine, "connect")
    def _pragma(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA busy_timeout=5000")
        cur.close()

    TestSessionLocal = sessionmaker(
        bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False
    )

    monkeypatch.setattr(db_session, "engine", test_engine)
    monkeypatch.setattr(db_session, "SessionLocal", TestSessionLocal)

    Base.metadata.create_all(bind=test_engine)
    db = TestSessionLocal()
    try:
        seed_platform_defaults(db, create_dev_demo_shop=False)
    finally:
        db.close()

    app = create_app()

    def _override_get_db():
        s = TestSessionLocal()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[db_session.get_db] = _override_get_db

    with TestClient(app) as tc:
        tc.session_factory = TestSessionLocal  # type: ignore[attr-defined]
        yield tc

    test_engine.dispose()
    get_settings.cache_clear()


def register_shop_helper(
    client: TestClient,
    *,
    email: str = "owner1@shop.in",
    shop_name: str = "Metro Xerox Hub",
    city: str = "Bengaluru",
    password: str = "SecurePass123!",
):
    resp = client.post(
        "/api/v1/auth/register-shop",
        json={
            "shop_name": shop_name,
            "owner_name": "Anita Rao",
            "business_email": email,
            "mobile_number": "+919800112233",
            "address": "42 MG Road, Commercial Complex",
            "city": city,
            "state": "Karnataka",
            "pincode": "560001",
            "password": password,
            "confirm_password": password,
        },
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    shop_id = data["user"]["shops"][0]["shop_id"]
    shop_slug = data["user"]["shops"][0]["shop_slug"]
    headers = {"Authorization": f"Bearer {data['access_token']}"}
    return {
        "auth": data,
        "shop_id": shop_id,
        "shop_slug": shop_slug,
        "headers": headers,
        "verification_code": data.get("verification_code_dev"),
    }
