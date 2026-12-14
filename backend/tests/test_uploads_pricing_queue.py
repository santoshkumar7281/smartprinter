import json
from concurrent.futures import ThreadPoolExecutor

from tests.conftest import (
    make_sample_docx_bytes,
    make_sample_pdf_bytes,
    make_sample_png_bytes,
    register_shop_helper,
)


def test_file_validation_rejects_spoofed_and_unsupported_files(client):
    reg = register_shop_helper(client, email="validate@shop.in")
    slug = reg["shop_slug"]

    # 1. Spoofed executable disguised as .pdf -> rejected by magic-byte check
    bad_pdf = client.post(
        f"/api/v1/public/shops/{slug}/requests",
        files=[("files", ("malware.pdf", b"MZ\x90\x00FAKE_EXE_PAYLOAD", "application/pdf"))],
        data={"options_json": json.dumps([{"copies": 1, "color_mode": "bw"}])},
    )
    assert bad_pdf.status_code == 400
    assert "PDF header" in bad_pdf.json()["detail"]

    # 2. Disallowed extension (.exe / .txt)
    bad_ext = client.post(
        f"/api/v1/public/shops/{slug}/requests",
        files=[("files", ("script.exe", b"hello", "application/octet-stream"))],
        data={"options_json": "[]"},
    )
    assert bad_ext.status_code == 400
    assert "not accepted" in bad_ext.json()["detail"]

    # 3. Out-of-bounds page range rejected
    pdf_2pg = make_sample_pdf_bytes(2)
    bad_range = client.post(
        f"/api/v1/public/shops/{slug}/requests",
        files=[("files", ("notes.pdf", pdf_2pg, "application/pdf"))],
        data={"options_json": json.dumps([{"copies": 1, "page_range": "1-5"}])},
    )
    assert bad_range.status_code == 400
    assert "out of bounds" in bad_range.json()["detail"]


def test_multifile_upload_pricing_and_lifecycle(client):
    reg = register_shop_helper(client, email="workflow@shop.in")
    shop_id = reg["shop_id"]
    slug = reg["shop_slug"]
    headers = reg["headers"]

    # Configure pricing: B&W = 2.00, Color = 10.00, A3 multiplier = 2.00, duplex discount = 10%
    client.patch(
        f"/api/v1/shops/{shop_id}/settings",
        headers=headers,
        json={
            "bw_price_per_page": "2.00",
            "color_price_per_page": "10.00",
            "a3_multiplier": "2.00",
            "duplex_discount_percent": "10.00",
            "delete_after_print": True,
        },
    )

    # Add a custom volume pricing rule: >= 10 pages A4 BW single = 1.50/page
    rule_resp = client.post(
        f"/api/v1/shops/{shop_id}/pricing-rules",
        headers=headers,
        json={
            "name": "Bulk BW A4",
            "paper_size": "A4",
            "color_mode": "bw",
            "sides": "single",
            "min_pages": 10,
            "price_per_page": "1.50",
        },
    )
    assert rule_resp.status_code == 201

    # Verify quote endpoint
    q_resp = client.post(
        f"/api/v1/public/shops/{slug}/quote",
        json={
            "items": [
                {
                    "filename": "report.pdf",
                    "page_count": 5,
                    "copies": 2,
                    "color_mode": "bw",
                    "sides": "single",
                    "paper_size": "A4",
                    "page_range": "1-5",
                },
                {
                    "filename": "poster.png",
                    "page_count": 1,
                    "copies": 1,
                    "color_mode": "color",
                    "sides": "single",
                    "paper_size": "A3",
                    "page_range": "all",
                },
            ]
        },
    )
    assert q_resp.status_code == 200
    quote = q_resp.json()
    # report.pdf: 5*2=10 pages -> triggers Bulk rule 1.50 * 10 = 15.00
    # poster.png: 1 page color A3 -> 10.00 * 2.00 = 20.00 -> Total 35.00
    assert quote["estimated_price"] == "35.00"
    assert quote["bw_pages"] == 10
    assert quote["color_pages"] == 1

    # Submit multi-file upload (PDF + DOCX + PNG)
    pdf_bytes = make_sample_pdf_bytes(4)
    docx_bytes = make_sample_docx_bytes()
    png_bytes = make_sample_png_bytes()

    options = [
        {"copies": 2, "color_mode": "bw", "sides": "single", "paper_size": "A4", "page_range": "1-2, 4"},
        {"copies": 1, "color_mode": "bw", "sides": "single", "paper_size": "A4", "page_range": "all"},
        {"copies": 1, "color_mode": "color", "sides": "single", "paper_size": "A4", "page_range": "all"},
    ]
    sub = client.post(
        f"/api/v1/public/shops/{slug}/requests",
        files=[
            ("files", ("assignment.pdf", pdf_bytes, "application/pdf")),
            (
                "files",
                (
                    "letter.docx",
                    docx_bytes,
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                ),
            ),
            ("files", ("diagram.png", png_bytes, "image/png")),
        ],
        data={
            "options_json": json.dumps(options),
            "customer_name": "Aarav Student",
            "customer_note": "Spiral bind after printing",
        },
    )
    assert sub.status_code == 201, sub.text
    created = sub.json()
    assert created["queue_number"].startswith("SP-")
    assert created["queue_number"].endswith("-00001")
    assert len(created["documents"]) == 3
    # PDF selected pages = 3 * 2 copies = 6 BW; DOCX = 1 BW; PNG = 1 Color => 7 BW (14.00) + 1 Color (10.00) = 24.00
    assert created["total_pages"] == 8
    assert created["estimated_price"] == "24.00"

    request_id = created["request_id"]
    tracking_token = created["tracking_token"]
    first_doc_id = created["documents"][0]["id"]

    # Customer tracks without logging in
    track = client.get(f"/api/v1/public/track/{tracking_token}")
    assert track.status_code == 200
    assert track.json()["status"] == "WAITING_APPROVAL"
    assert track.json()["can_cancel"] is True

    # Shop operator downloads decrypted document securely
    dl = client.get(
        f"/api/v1/shops/{shop_id}/requests/{request_id}/documents/{first_doc_id}/download",
        headers=headers,
    )
    assert dl.status_code == 200
    assert dl.content == pdf_bytes
    assert dl.headers["cache-control"].startswith("no-store")

    # Approve & lock
    app_resp = client.post(f"/api/v1/shops/{shop_id}/requests/{request_id}/approve", headers=headers)
    assert app_resp.status_code == 200
    assert app_resp.json()["status"] == "APPROVED"

    # Customer can no longer cancel after approval
    late_cancel = client.post(f"/api/v1/public/track/{tracking_token}/cancel")
    assert late_cancel.status_code == 400

    # Desktop submits real spooler job
    job_resp = client.post(
        f"/api/v1/shops/{shop_id}/requests/{request_id}/jobs",
        headers=headers,
        json={
            "document_id": first_doc_id,
            "printer_system_name": "Microsoft Print to PDF",
            "windows_spooler_job_id": 42,
            "spooler_status": "SUBMITTED",
            "raw_spooler_state": "SPOOLING",
        },
    )
    assert job_resp.status_code == 201
    job_id = job_resp.json()["id"]

    # Verify status moved to PRINTING
    assert client.get(f"/api/v1/public/track/{tracking_token}").json()["status"] == "PRINTING"

    # Desktop reports job COMPLETED -> triggers delete_after_print!
    done_job = client.patch(
        f"/api/v1/shops/{shop_id}/requests/{request_id}/jobs/{job_id}",
        headers=headers,
        json={
            "spooler_status": "COMPLETED",
            "raw_spooler_state": "PRINTED",
            "mark_request_completed": True,
        },
    )
    assert done_job.status_code == 200

    final_track = client.get(f"/api/v1/public/track/{tracking_token}").json()
    assert final_track["status"] == "COMPLETED"

    # Document must now be securely purged (410 Gone)
    after_purge = client.get(
        f"/api/v1/shops/{shop_id}/requests/{request_id}/documents/{first_doc_id}/download",
        headers=headers,
    )
    assert after_purge.status_code == 410


def test_failed_job_retry_and_customer_cancel(client):
    reg = register_shop_helper(client, email="retry@shop.in")
    slug = reg["shop_slug"]
    shop_id = reg["shop_id"]
    headers = reg["headers"]

    # Submit request 1 and fail -> retry
    r1 = client.post(
        f"/api/v1/public/shops/{slug}/requests",
        files=[("files", ("doc1.pdf", make_sample_pdf_bytes(1), "application/pdf"))],
        data={"options_json": json.dumps([{"copies": 1}])},
    ).json()
    req1_id = r1["request_id"]
    client.post(f"/api/v1/shops/{shop_id}/requests/{req1_id}/approve", headers=headers)
    job = client.post(
        f"/api/v1/shops/{shop_id}/requests/{req1_id}/jobs",
        headers=headers,
        json={
            "printer_system_name": "HP LaserJet",
            "spooler_status": "FAILED",
            "error_message": "Paper jam detected in Tray 1",
        },
    )
    assert job.status_code == 201
    assert client.get(f"/api/v1/shops/{shop_id}/requests/{req1_id}", headers=headers).json()["status"] == "FAILED"

    retried = client.post(f"/api/v1/shops/{shop_id}/requests/{req1_id}/retry", headers=headers)
    assert retried.status_code == 200
    assert retried.json()["status"] == "WAITING_APPROVAL"

    # Submit request 2 and cancel from customer tracker
    r2 = client.post(
        f"/api/v1/public/shops/{slug}/requests",
        files=[("files", ("doc2.png", make_sample_png_bytes(), "image/png"))],
        data={"options_json": json.dumps([{"copies": 1}])},
    ).json()
    cancelled = client.post(f"/api/v1/public/track/{r2['tracking_token']}/cancel")
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"


def test_concurrent_customer_requests_unique_queue_numbers(client):
    reg = register_shop_helper(client, email="concurrent@shop.in")
    slug = reg["shop_slug"]
    pdf_bytes = make_sample_pdf_bytes(1)

    def _submit(i: int):
        resp = client.post(
            f"/api/v1/public/shops/{slug}/requests",
            files=[("files", (f"doc_{i}.pdf", pdf_bytes, "application/pdf"))],
            data={"options_json": json.dumps([{"copies": 1}])},
        )
        return resp.status_code, resp.json()

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(_submit, range(10)))

    statuses = [r[0] for r in results]
    assert all(s == 201 for s in statuses), results
    queue_numbers = [r[1]["queue_number"] for r in results]
    assert len(set(queue_numbers)) == 10, f"Duplicate queue numbers detected: {queue_numbers}"


def test_idempotent_retry_and_413_oversized_upload(client):
    reg = register_shop_helper(client, email="idemp@shop.in", shop_name="Safe Upload Print")
    slug = reg["shop_slug"]
    shop_id = reg["shop_id"]
    headers = reg["headers"]

    # Set max upload size to 1 MB to verify HTTP 413 handling cleanly
    client.patch(
        f"/api/v1/shops/{shop_id}/settings",
        headers=headers,
        json={"max_upload_size_mb": 1},
    )
    pdf_oversized = make_sample_pdf_bytes(1) + b"\n%" + (b"X" * (1100 * 1024))
    too_big = client.post(
        f"/api/v1/public/shops/{slug}/requests",
        files=[("files", ("huge.pdf", pdf_oversized, "application/pdf"))],
        data={"options_json": json.dumps([{"copies": 1}])},
    )
    assert too_big.status_code == 413
    assert "exceeds the maximum size limit" in too_big.json()["detail"]

    # Same X-Idempotency-Key retried twice MUST NOT create a duplicate print request
    pdf_small = make_sample_pdf_bytes(1)
    idem_headers = {"X-Idempotency-Key": "mobile-retry-key-001"}
    first = client.post(
        f"/api/v1/public/shops/{slug}/requests",
        headers=idem_headers,
        files=[("files", ("notes.pdf", pdf_small, "application/pdf"))],
        data={"options_json": json.dumps([{"copies": 1}])},
    )
    second = client.post(
        f"/api/v1/public/shops/{slug}/requests",
        headers=idem_headers,
        files=[("files", ("notes.pdf", pdf_small, "application/pdf"))],
        data={"options_json": json.dumps([{"copies": 1}])},
    )
    assert first.status_code == 201 and second.status_code == 201
    assert first.json()["request_id"] == second.json()["request_id"]
    assert first.json()["queue_number"] == second.json()["queue_number"]
    all_reqs = client.get(f"/api/v1/shops/{shop_id}/requests", headers=headers).json()
    assert len(all_reqs) == 1
