import json
from datetime import timedelta

from app.db.base import utcnow
from app.models.printing import PrintRequest
from app.services.retention import sweep_expired_documents
from tests.conftest import make_sample_pdf_bytes, register_shop_helper


def test_strict_tenant_isolation_between_shops_and_platform_admin(client):
    shop_a = register_shop_helper(client, email="shopa@print.in", shop_name="Alpha Xerox")
    shop_b = register_shop_helper(client, email="shopb@print.in", shop_name="Beta Xerox")

    # Customer submits private document to Shop A
    sub = client.post(
        f"/api/v1/public/shops/{shop_a['shop_slug']}/requests",
        files=[("files", ("confidential.pdf", make_sample_pdf_bytes(2), "application/pdf"))],
        data={"options_json": json.dumps([{"copies": 1}])},
    )
    assert sub.status_code == 201
    req_id = sub.json()["request_id"]
    doc_id = sub.json()["documents"][0]["id"]

    # Shop B MUST be blocked from every Shop A endpoint
    assert (
        client.get(f"/api/v1/shops/{shop_a['shop_id']}/requests", headers=shop_b["headers"]).status_code
        == 403
    )
    assert (
        client.get(
            f"/api/v1/shops/{shop_a['shop_id']}/requests/{req_id}/documents/{doc_id}/download",
            headers=shop_b["headers"],
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/shops/{shop_a['shop_id']}/requests/{req_id}/approve",
            headers=shop_b["headers"],
        ).status_code
        == 403
    )
    assert (
        client.get(f"/api/v1/shops/{shop_a['shop_id']}/analytics", headers=shop_b["headers"]).status_code
        == 403
    )

    # Platform Admin signs in — CAN manage shops, CANNOT download Shop A's customer documents!
    admin_login = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@smartprinter.in", "password": "ChangeMeAdmin123!"},
    )
    assert admin_login.status_code == 200
    admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

    assert (
        client.get(
            f"/api/v1/shops/{shop_a['shop_id']}/requests/{req_id}/documents/{doc_id}/download",
            headers=admin_headers,
        ).status_code
        == 403
    )

    # Platform admin CAN view health, shops list, and suspend/reactivate Shop A
    health = client.get("/api/v1/admin/health", headers=admin_headers)
    assert health.status_code == 200
    assert health.json()["total_shops"] == 2

    suspend = client.patch(
        f"/api/v1/admin/shops/{shop_a['shop_id']}",
        headers=admin_headers,
        json={"status": "suspended"},
    )
    assert suspend.status_code == 200
    assert suspend.json()["status"] == "suspended"

    # Suspended shop rejects new customer uploads
    blocked_upload = client.post(
        f"/api/v1/public/shops/{shop_a['shop_slug']}/requests",
        files=[("files", ("doc.pdf", make_sample_pdf_bytes(1), "application/pdf"))],
        data={"options_json": "[]"},
    )
    assert blocked_upload.status_code == 403

    # Reactivate shop
    reactivate = client.patch(
        f"/api/v1/admin/shops/{shop_a['shop_id']}",
        headers=admin_headers,
        json={"status": "active", "is_active": True},
    )
    assert reactivate.status_code == 200


def test_billing_analytics_csv_pdf_export_and_support(client):
    reg = register_shop_helper(client, email="billing@shop.in", shop_name="Star Print")
    shop_id = reg["shop_id"]
    headers = reg["headers"]

    # Create and complete one request
    sub = client.post(
        f"/api/v1/public/shops/{reg['shop_slug']}/requests",
        files=[("files", ("invoice.pdf", make_sample_pdf_bytes(3), "application/pdf"))],
        data={"options_json": json.dumps([{"copies": 2, "color_mode": "color"}])},
    ).json()
    req_id = sub["request_id"]
    client.post(f"/api/v1/shops/{shop_id}/requests/{req_id}/approve", headers=headers)
    job = client.post(
        f"/api/v1/shops/{shop_id}/requests/{req_id}/jobs",
        headers=headers,
        json={"printer_system_name": "Canon Color", "spooler_status": "SUBMITTED"},
    ).json()
    client.patch(
        f"/api/v1/shops/{shop_id}/requests/{req_id}/jobs/{job['id']}",
        headers=headers,
        json={"spooler_status": "COMPLETED", "mark_request_completed": True},
    )
    pay = client.post(
        f"/api/v1/shops/{shop_id}/requests/{req_id}/payments",
        headers=headers,
        json={"amount": "60.00", "method": "upi_manual", "status": "paid", "reference_code": "UPI123"},
    )
    assert pay.status_code == 200
    assert pay.json()["status"] == "paid"

    dash = client.get(f"/api/v1/shops/{shop_id}/dashboard", headers=headers).json()
    assert dash["completed_requests_today"] == 1
    assert dash["today_revenue"] == "60.00"

    analytics = client.get(f"/api/v1/shops/{shop_id}/analytics", headers=headers).json()
    assert analytics["color_page_count"] == 6
    assert analytics["daily_earnings"] == "60.00"

    csv_resp = client.get(f"/api/v1/shops/{shop_id}/reports/export.csv", headers=headers)
    assert csv_resp.status_code == 200
    assert "Queue Number" in csv_resp.text
    assert sub["queue_number"] in csv_resp.text

    pdf_resp = client.get(f"/api/v1/shops/{shop_id}/reports/export.pdf", headers=headers)
    assert pdf_resp.status_code == 200
    assert pdf_resp.content.startswith(b"%PDF-")

    # Support contact form -> Admin sees ticket
    contact = client.post(
        "/api/v1/public/support/contact",
        json={
            "name": "Vikram Owner",
            "email": "vikram@xerox.in",
            "subject": "Need setup help",
            "message": "Please help configure network Ricoh printer on Windows 11.",
        },
    )
    assert contact.status_code == 201
    ticket_id = contact.json()["id"]

    admin_token = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@smartprinter.in", "password": "ChangeMeAdmin123!"},
    ).json()["access_token"]
    tickets = client.get(
        "/api/v1/admin/support", headers={"Authorization": f"Bearer {admin_token}"}
    ).json()
    assert any(t["id"] == ticket_id for t in tickets)


def test_websocket_realtime_notifications_and_retention_sweep(client):
    reg = register_shop_helper(client, email="ws@shop.in", shop_name="Live Print")
    shop_id = reg["shop_id"]
    token = reg["auth"]["access_token"]

    with client.websocket_connect(f"/api/v1/ws/shop/{shop_id}?token={token}&client=desktop") as ws:
        hello = ws.receive_json()
        assert hello["event"] == "connected"

        # Customer uploads while desktop WS is connected -> desktop receives instant push
        sub = client.post(
            f"/api/v1/public/shops/{reg['shop_slug']}/requests",
            files=[("files", ("live.pdf", make_sample_pdf_bytes(1), "application/pdf"))],
            data={"options_json": json.dumps([{"copies": 1}])},
        )
        assert sub.status_code == 201
        pushed = ws.receive_json()
        assert pushed["event"] == "request.created"
        assert pushed["data"]["queue_number"] == sub.json()["queue_number"]

    # Force retention expiry and run sweep -> verifies encrypted file gets purged
    req_id = sub.json()["request_id"]
    doc_id = sub.json()["documents"][0]["id"]
    db = client.session_factory()
    try:
        req_row = db.get(PrintRequest, req_id)
        req_row.retention_expires_at = utcnow() - timedelta(minutes=5)
        db.commit()
        purged = sweep_expired_documents(db)
        assert purged == 1
    finally:
        db.close()

    after = client.get(
        f"/api/v1/shops/{shop_id}/requests/{req_id}/documents/{doc_id}/download",
        headers=reg["headers"],
    )
    assert after.status_code == 410
