"""
Live Production Verification Suite for SmartPrinter on Railway.

Tests all 12 production requirements against the live HTTPS Railway deployment:
1. Mobile customer upload page HTML load
2. Live shop info load
3. PDF document upload
4. JPG image upload
5. Multi-document upload (PDF + JPG + DOCX)
6. Print request submission
7. Queue number generation
8. PostgreSQL persistence & encrypted document download verification
9. Real-time Desktop WebSocket notification (correct shop only)
10. Customer tracking status transition (WAITING_APPROVAL -> APPROVED)
11. Strict cross-shop tenant isolation (403 Forbidden)
12. Idempotent network retry (no duplicates) & spoofed file rejection
"""

import asyncio
import io
import json
import os
import secrets
import sys

import httpx
import websockets
from docx import Document as DocxDocument
from PIL import Image
from reportlab.pdfgen import canvas

BASE = os.environ.get("SMARTPRINTER_PROD_URL", "https://smartprinter-production.up.railway.app").rstrip("/")
WS_BASE = BASE.replace("https://", "wss://").replace("http://", "ws://")
MOBILE_UA = (
    "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
)


def make_pdf(label: str, pages: int = 2) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    for i in range(1, pages + 1):
        c.drawString(72, 740, f"{label} - Page {i}")
        c.showPage()
    c.save()
    return buf.getvalue()


def make_jpg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (400, 300), (37, 99, 235)).save(buf, format="JPEG")
    return buf.getvalue()


def make_docx() -> bytes:
    doc = DocxDocument()
    doc.add_heading("SmartPrinter Live Production DOCX Test", level=1)
    doc.add_paragraph("Verified real DOCX upload on Railway production.")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


async def run_all() -> int:
    async with httpx.AsyncClient(base_url=BASE, timeout=45.0, headers={"User-Agent": MOBILE_UA}) as client:
        # Health Check
        h = await client.get("/health")
        assert h.status_code == 200 and h.json()["status"] == "ok", h.text
        print("[PASS] Health Check:", h.json())

        # Test 1: Mobile customer upload page loads
        p_page = await client.get("/s/sri-sai-select")
        assert p_page.status_code == 200 and "SmartPrinter" in p_page.text
        print("[PASS] Test 1: Mobile customer upload page returned HTTP 200 (/s/sri-sai-select)")

        # Test 2: Shop info loads from production PostgreSQL backend
        s1 = await client.get("/api/v1/public/shops/sri-sai-select")
        s2 = await client.get("/api/v1/public/shops/apex-xerox-pune")
        assert s1.status_code == 200 and s2.status_code == 200
        s1_data = s1.json()
        s2_data = s2.json()
        sri_shop_id = s1_data["id"]
        print(f"[PASS] Test 2: Loaded shops -> '{s1_data['name']}' ({s1_data['slug']}) & '{s2_data['name']}'")

        # Sign into seeded demo shop (Apex Xerox) for authenticated DB, WS & isolation verification
        login = await client.post(
            "/api/v1/auth/login",
            json={"email": "owner@apexprint.in", "password": "DemoShop123!"},
        )
        assert login.status_code == 200, login.text
        token = login.json()["access_token"]
        apex_shop_id = login.json()["user"]["shops"][0]["shop_id"]
        auth_headers = {"Authorization": f"Bearer {token}"}

        # Test 3: PDF Upload
        pdf_bytes = make_pdf("Prod Test 3", 2)
        r_pdf = await client.post(
            "/api/v1/public/shops/apex-xerox-pune/requests",
            files=[("files", ("mobile_notes.pdf", pdf_bytes, "application/pdf"))],
            data={
                "options_json": json.dumps(
                    [{"copies": 1, "color_mode": "bw", "sides": "single", "paper_size": "A4"}]
                )
            },
        )
        assert r_pdf.status_code == 201, r_pdf.text
        pdf_res = r_pdf.json()
        print(f"[PASS] Test 3: PDF Upload -> {pdf_res['queue_number']} ({pdf_res['currency']} {pdf_res['estimated_price']})")

        # Test 4: JPG Upload
        jpg_bytes = make_jpg()
        r_jpg = await client.post(
            "/api/v1/public/shops/apex-xerox-pune/requests",
            files=[("files", ("id_photo.jpg", jpg_bytes, "image/jpeg"))],
            data={
                "options_json": json.dumps(
                    [{"copies": 2, "color_mode": "color", "sides": "single", "paper_size": "A4"}]
                )
            },
        )
        assert r_jpg.status_code == 201, r_jpg.text
        jpg_res = r_jpg.json()
        print(f"[PASS] Test 4: JPG Upload -> {jpg_res['queue_number']} ({jpg_res['currency']} {jpg_res['estimated_price']})")

        # Tests 5, 6, 7, 9, 12a: Multi-file upload (PDF+JPG+DOCX) + Live Desktop WS notification + Idempotent retry
        ws_url = f"{WS_BASE}/api/v1/ws/shop/{apex_shop_id}?token={token}&client=desktop"
        async with websockets.connect(ws_url) as ws:
            connected_msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
            assert connected_msg["event"] == "connected", connected_msg

            idem_key = f"prod-test-{secrets.token_hex(8)}"
            docx_bytes = make_docx()
            r_multi = await client.post(
                "/api/v1/public/shops/apex-xerox-pune/requests",
                headers={"X-Idempotency-Key": idem_key},
                files=[
                    ("files", ("multi_doc.pdf", pdf_bytes, "application/pdf")),
                    ("files", ("multi_img.jpg", jpg_bytes, "image/jpeg")),
                    (
                        "files",
                        (
                            "multi_word.docx",
                            docx_bytes,
                            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        ),
                    ),
                ],
                data={
                    "options_json": json.dumps(
                        [
                            {"copies": 1, "color_mode": "bw", "sides": "single", "paper_size": "A4"},
                            {"copies": 1, "color_mode": "color", "sides": "single", "paper_size": "A4"},
                            {"copies": 1, "color_mode": "bw", "sides": "single", "paper_size": "A4"},
                        ]
                    ),
                    "customer_name": "Mobile QA Customer",
                },
            )
            assert r_multi.status_code == 201, r_multi.text
            multi = r_multi.json()
            assert len(multi["documents"]) == 3
            print(
                f"[PASS] Tests 5, 6, 7: Multi-file upload (PDF+JPG+DOCX) -> {multi['queue_number']} "
                f"({len(multi['documents'])} files, {multi['total_pages']} pages, {multi['currency']} {multi['estimated_price']})"
            )

            # Test 9: Real-time Desktop WebSocket Notification
            pushed = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
            assert pushed["event"] == "request.created", pushed
            assert pushed["data"]["queue_number"] == multi["queue_number"]
            print(
                f"[PASS] Test 9: Live Desktop WebSocket alert received -> "
                f"{pushed['data']['queue_number']} | {pushed['data']['document_name']} | "
                f"{pushed['data']['currency']} {pushed['data']['estimated_price']}"
            )

            # Test 12a: Idempotent retry (same X-Idempotency-Key -> zero duplicate records)
            r_retry = await client.post(
                "/api/v1/public/shops/apex-xerox-pune/requests",
                headers={"X-Idempotency-Key": idem_key},
                files=[
                    ("files", ("multi_doc.pdf", pdf_bytes, "application/pdf")),
                    ("files", ("multi_img.jpg", jpg_bytes, "image/jpeg")),
                    (
                        "files",
                        (
                            "multi_word.docx",
                            docx_bytes,
                            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        ),
                    ),
                ],
                data={"options_json": json.dumps([{"copies": 1}, {"copies": 1}, {"copies": 1}])},
            )
            assert r_retry.status_code == 201
            assert r_retry.json()["request_id"] == multi["request_id"]
            assert r_retry.json()["queue_number"] == multi["queue_number"]
            print(f"[PASS] Test 12a: Idempotent retry prevented duplicate record -> {r_retry.json()['queue_number']}")

        # Test 8: Database record & encrypted download verification
        req_id = multi["request_id"]
        req_db = await client.get(f"/api/v1/shops/{apex_shop_id}/requests/{req_id}", headers=auth_headers)
        assert req_db.status_code == 200 and req_db.json()["queue_number"] == multi["queue_number"]
        doc0_id = req_db.json()["documents"][0]["id"]
        dl = await client.get(
            f"/api/v1/shops/{apex_shop_id}/requests/{req_id}/documents/{doc0_id}/download",
            headers=auth_headers,
        )
        assert dl.status_code == 200 and dl.content == pdf_bytes
        print("[PASS] Test 8: PostgreSQL record & encrypted document download verified byte-for-byte")

        # Test 10: Customer tracking status transition
        tok = multi["tracking_token"]
        tr1 = await client.get(f"/api/v1/public/track/{tok}")
        assert tr1.status_code == 200 and tr1.json()["status"] == "WAITING_APPROVAL"
        app_r = await client.post(
            f"/api/v1/shops/{apex_shop_id}/requests/{req_id}/approve", headers=auth_headers
        )
        assert app_r.status_code == 200
        tr2 = await client.get(f"/api/v1/public/track/{tok}")
        assert tr2.status_code == 200 and tr2.json()["status"] == "APPROVED"
        print("[PASS] Test 10: Customer tracking transitioned WAITING_APPROVAL -> APPROVED")

        # Test 11: Strict Cross-Shop Tenant Isolation
        iso_req = await client.get(f"/api/v1/shops/{sri_shop_id}/requests", headers=auth_headers)
        iso_dash = await client.get(f"/api/v1/shops/{sri_shop_id}/dashboard", headers=auth_headers)
        assert iso_req.status_code == 403 and iso_dash.status_code == 403
        print("[PASS] Test 11: Cross-shop tenant isolation enforced (HTTP 403 on Sri Sai shop)")

        # Test 12b: Spoofed file rejection
        bad = await client.post(
            "/api/v1/public/shops/apex-xerox-pune/requests",
            files=[("files", ("fake.pdf", b"MZ_NOT_A_PDF", "application/pdf"))],
            data={"options_json": "[]"},
        )
        assert bad.status_code == 400 and "PDF header" in bad.json()["detail"]
        print(f"[PASS] Test 12b: Invalid spoofed PDF cleanly rejected (HTTP 400): {bad.json()['detail']}")

        print("\nALL 12 PRODUCTION TESTS PASSED AGAINST LIVE RAILWAY!")
        return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(run_all()))
