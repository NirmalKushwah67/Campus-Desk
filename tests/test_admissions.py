from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import create_access_token, hash_password
from app.models.user import User, UserRole

VALID_PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF"
VALID_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16


def _headers_for_role(db: Session, email: str, role: UserRole) -> dict[str, str]:
    user = User(
        full_name=f"{role.value.title()} User",
        email=email,
        password_hash=hash_password("secret123"),
        role=role.value,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token(subject=str(user.id), role=user.role)
    return {"Authorization": f"Bearer {token}"}


def test_admission_apply_status_and_admin_review(
    client: TestClient,
    db_session: Session,
    tmp_path,
    monkeypatch,
):
    settings = get_settings()
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))

    # 1. Applicant submits valid PDF
    res = client.post(
        "/admissions/apply",
        data={
            "full_name": "Maya Applicant",
            "email": "Maya@Example.com",
            "phone": "555-0100",
            "statement": "Excited to join CampusDesk!",
        },
        files={"document": ("transcript.pdf", VALID_PDF, "application/pdf")},
    )
    assert res.status_code == 201
    created = res.json()
    tracking_code = created["tracking_code"]
    assert created["status"] == "pending"
    assert "document_stored_name" not in created

    # 2. Applicant checks status (requires matching tracking_code + email)
    status_res = client.get(
        f"/admissions/status?tracking_code={tracking_code}&email=maya@example.com"
    )
    assert status_res.status_code == 200
    assert status_res.json()["status"] == "pending"

    wrong_email = client.get(
        f"/admissions/status?tracking_code={tracking_code}&email=other@example.com"
    )
    assert wrong_email.status_code == 404

    # 3. Private document is NOT accessible to visitor or student
    app_id = created["id"]
    assert client.get(f"/admin/admissions/{app_id}/document").status_code == 401
    student_headers = _headers_for_role(db_session, "stu@example.com", UserRole.STUDENT)
    assert client.get(f"/admin/admissions/{app_id}/document", headers=student_headers).status_code == 403

    # 4. Admin lists applications, downloads private doc, and approves
    admin_headers = _headers_for_role(db_session, "admin@example.com", UserRole.ADMIN)
    list_res = client.get("/admin/admissions", headers=admin_headers)
    assert list_res.status_code == 200
    assert len(list_res.json()) == 1

    doc_res = client.get(f"/admin/admissions/{app_id}/document", headers=admin_headers)
    assert doc_res.status_code == 200
    assert doc_res.content == VALID_PDF

    review_res = client.patch(
        f"/admin/admissions/{app_id}/review",
        json={"status": "approved", "admin_remarks": "Welcome aboard!"},
        headers=admin_headers,
    )
    assert review_res.status_code == 200
    assert review_res.json()["status"] == "approved"

    # 5. Applicant sees updated status and remarks
    updated_status = client.get(
        f"/admissions/status?tracking_code={tracking_code}&email=maya@example.com"
    )
    assert updated_status.json()["status"] == "approved"
    assert updated_status.json()["admin_remarks"] == "Welcome aboard!"


def test_admission_rejects_invalid_and_oversized_files(
    client: TestClient,
    tmp_path,
    monkeypatch,
):
    settings = get_settings()
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))
    monkeypatch.setattr(settings, "max_upload_size_bytes", 100)

    # Disallowed extension
    bad_ext = client.post(
        "/admissions/apply",
        data={"full_name": "Test User", "email": "t@example.com", "phone": "555-0101"},
        files={"document": ("notes.txt", b"hello", "text/plain")},
    )
    assert bad_ext.status_code == 400

    # Invalid email format
    bad_email = client.post(
        "/admissions/apply",
        data={"full_name": "Test User", "email": "not-an-email", "phone": "555-0101"},
        files={"document": ("doc.pdf", VALID_PDF, "application/pdf")},
    )
    assert bad_email.status_code == 422

    # Fake PDF magic bytes
    fake_pdf = client.post(
        "/admissions/apply",
        data={"full_name": "Test User", "email": "t@example.com", "phone": "555-0101"},
        files={"document": ("fake.pdf", b"not-a-pdf", "application/pdf")},
    )
    assert fake_pdf.status_code == 400

    # Oversized PNG (> 100 bytes)
    big_png = client.post(
        "/admissions/apply",
        data={"full_name": "Test User", "email": "t@example.com", "phone": "555-0101"},
        files={"document": ("big.png", VALID_PNG + b"\x00" * 200, "image/png")},
    )
    assert big_png.status_code == 413


def test_admission_page_serves_html(client: TestClient):
    res = client.get("/admission")
    assert res.status_code == 200
    assert "Online Admission Form" in res.text
