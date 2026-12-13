from tests.conftest import make_sample_png_bytes, register_shop_helper


def test_health_endpoint(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"
    assert body["storage"] == "ok"


def test_full_six_step_shop_registration_and_onboarding(client):
    # Step 1 & 2: Shop details + Account creation
    reg = register_shop_helper(client, email="metro@xerox.in", shop_name="Metro Print Studio")
    headers = reg["headers"]
    shop_id = reg["shop_id"]
    code = reg["verification_code"]
    assert code is not None and len(code) == 6

    # Verify email
    v_resp = client.post(
        "/api/v1/auth/verify-email",
        json={"email": "metro@xerox.in", "code": code},
    )
    assert v_resp.status_code == 200
    assert v_resp.json()["verified"] is True

    # Step 3: Printer configuration
    p_resp = client.post(
        f"/api/v1/shops/{shop_id}/printers/sync",
        headers=headers,
        json={
            "printers": [
                {
                    "name": "HP LaserJet Pro M404dn",
                    "system_name": "HP LaserJet Pro M404dn",
                    "driver_name": "HP Universal Printing PCL 6",
                    "port_name": "USB001",
                    "is_default": True,
                    "is_online": True,
                    "supports_color": False,
                    "supports_duplex": True,
                    "supported_paper_sizes": ["A4", "Letter"],
                    "default_paper_size": "A4",
                }
            ]
        },
    )
    assert p_resp.status_code == 200
    assert len(p_resp.json()) == 1
    assert p_resp.json()[0]["supports_duplex"] is True

    # Step 4: Shop preferences & pricing
    s_resp = client.patch(
        f"/api/v1/shops/{shop_id}/settings",
        headers=headers,
        json={
            "bw_price_per_page": "2.50",
            "color_price_per_page": "12.00",
            "supported_paper_sizes": ["A4", "A3"],
            "accepted_file_types": ["pdf", "docx", "jpg", "jpeg", "png"],
            "max_upload_size_mb": 20,
            "retention_hours": 12,
            "delete_after_print": True,
        },
    )
    assert s_resp.status_code == 200
    assert s_resp.json()["bw_price_per_page"] == "2.50"
    assert s_resp.json()["delete_after_print"] is True

    # Step 5: QR PNG + Printable PDF Poster generation
    qr_png = client.get(f"/api/v1/shops/{shop_id}/qr/png", headers=headers)
    assert qr_png.status_code == 200
    assert qr_png.headers["content-type"] == "image/png"
    assert qr_png.content.startswith(b"\x89PNG")

    qr_pdf = client.get(f"/api/v1/shops/{shop_id}/qr/poster.pdf", headers=headers)
    assert qr_pdf.status_code == 200
    assert qr_pdf.headers["content-type"] == "application/pdf"
    assert qr_pdf.content.startswith(b"%PDF-")

    # Step 6: Complete onboarding
    done_resp = client.post(
        f"/api/v1/shops/{shop_id}/onboarding",
        headers=headers,
        json={"step": 6, "completed": True},
    )
    assert done_resp.status_code == 200
    assert done_resp.json()["onboarding_completed"] is True
    assert done_resp.json()["onboarding_step"] == 6


def test_auth_login_refresh_and_logout_revocation(client):
    reg = register_shop_helper(client, email="auth@shop.in", password="StrongPassword9!")

    # Wrong password rejected
    bad = client.post("/api/v1/auth/login", json={"email": "auth@shop.in", "password": "wrong"})
    assert bad.status_code == 401

    # Valid login
    ok = client.post(
        "/api/v1/auth/login",
        json={"email": "auth@shop.in", "password": "StrongPassword9!"},
    )
    assert ok.status_code == 200
    tokens = ok.json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == "auth@shop.in"

    # Refresh token works
    ref = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert ref.status_code == 200
    new_headers = {"Authorization": f"Bearer {ref.json()['access_token']}"}

    # Logout revokes active tokens immediately
    out = client.post("/api/v1/auth/logout", headers=new_headers)
    assert out.status_code == 200

    revoked_me = client.get("/api/v1/auth/me", headers=new_headers)
    assert revoked_me.status_code == 401


def test_employee_rbac_permissions(client):
    reg = register_shop_helper(client, email="owner.rbac@shop.in")
    shop_id = reg["shop_id"]
    owner_headers = reg["headers"]

    # Owner creates an operator
    emp_resp = client.post(
        f"/api/v1/shops/{shop_id}/employees",
        headers=owner_headers,
        json={
            "email": "operator@shop.in",
            "full_name": "Kiran Operator",
            "password": "OperatorPass123!",
            "role": "operator",
        },
    )
    assert emp_resp.status_code == 201

    op_login = client.post(
        "/api/v1/auth/login",
        json={"email": "operator@shop.in", "password": "OperatorPass123!"},
    )
    op_headers = {"Authorization": f"Bearer {op_login.json()['access_token']}"}

    # Operator CAN view dashboard & queue
    assert client.get(f"/api/v1/shops/{shop_id}/dashboard", headers=op_headers).status_code == 200
    assert client.get(f"/api/v1/shops/{shop_id}/requests", headers=op_headers).status_code == 200

    # Operator CANNOT modify shop settings or invite employees
    assert (
        client.patch(
            f"/api/v1/shops/{shop_id}/settings",
            headers=op_headers,
            json={"bw_price_per_page": "99.00"},
        ).status_code
        == 403
    )
    assert client.get(f"/api/v1/shops/{shop_id}/employees", headers=op_headers).status_code == 403


def test_shop_logo_upload_and_public_serving(client):
    reg = register_shop_helper(client, email="logo@shop.in")
    resp = client.post(
        f"/api/v1/shops/{reg['shop_id']}/logo",
        headers=reg["headers"],
        files={"file": ("logo.png", make_sample_png_bytes(), "image/png")},
    )
    assert resp.status_code == 200
    assert resp.json()["has_logo"] is True

    logo_get = client.get(f"/api/v1/public/shops/{reg['shop_slug']}/logo")
    assert logo_get.status_code == 200
    assert logo_get.content.startswith(b"\x89PNG")
