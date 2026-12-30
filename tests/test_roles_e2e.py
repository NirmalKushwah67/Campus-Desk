from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db.init_db import seed_demo_data
from app.models.user import User


def _login(client: TestClient, email: str, password: str) -> dict[str, str]:
    res = client.post("/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_seed_demo_data_is_idempotent_and_covers_all_modules(
    client: TestClient,
    db_session: Session,
    tmp_path,
    monkeypatch,
):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "upload_dir", str(tmp_path))
    seed_demo_data(db_session)
    seed_demo_data(db_session)  # Calling twice must not duplicate
    assert db_session.query(User).count() == 5

    # 1. Visitor checks public modules
    assert len(client.get("/public/courses").json()) == 14
    assert len(client.get("/public/teachers").json()) == 2
    assert len(client.get("/public/locations").json()) == 4
    assert len(client.get("/public/events").json()) == 2
    assert len(client.get("/public/notices").json()) == 1  # only 'all' notice for visitor

    # Visitor blocked from private endpoints
    assert client.get("/student/fees").status_code == 401
    assert client.get("/teacher/meetings").status_code == 401
    assert client.get("/admin/dashboard").status_code == 401

    # 2. Student logs in & accesses own data only
    stu_headers = _login(client, "alice@campusdesk.edu", "student123")
    assert len(client.get("/student/fees", headers=stu_headers).json()) == 2
    assert len(client.get("/student/meetings", headers=stu_headers).json()) == 1
    assert len(client.get("/student/complaints", headers=stu_headers).json()) == 1
    assert client.get("/teacher/meetings", headers=stu_headers).status_code == 403
    assert client.get("/admin/dashboard", headers=stu_headers).status_code == 403

    # 3. Teacher logs in & accesses own meetings
    teach_headers = _login(client, "grace.hopper@campusdesk.edu", "teacher123")
    assert len(client.get("/teacher/meetings", headers=teach_headers).json()) == 1
    assert client.get("/student/fees", headers=teach_headers).status_code == 403
    assert client.get("/admin/dashboard", headers=teach_headers).status_code == 403

    # 4. Admin logs in & accesses dashboard
    admin_headers = _login(client, "admin@campusdesk.edu", "admin123")
    dash = client.get("/admin/dashboard", headers=admin_headers).json()
    assert dash["admissions"]["pending"] == 1
    assert dash["complaints"]["open"] == 1
    assert dash["events"]["total_events"] == 2
    assert dash["unpaid_fees"]["count"] == 2
    assert client.get("/student/fees", headers=admin_headers).status_code == 403
    assert client.get("/teacher/meetings", headers=admin_headers).status_code == 403

    # Demo admission document exists on disk and is downloadable by admin
    demo_adm_id = dash["admissions"]["pending_items"][0]["id"]
    doc_res = client.get(f"/admin/admissions/{demo_adm_id}/document", headers=admin_headers)
    assert doc_res.status_code == 200
    assert doc_res.content.startswith(b"%PDF-")


def test_all_web_pages_are_consistent_and_mobile_friendly(client: TestClient):
    pages = (
        "/",
        "/events",
        "/admission",
        "/helpdesk",
        "/map",
        "/student",
        "/teacher",
        "/admin",
        "/login",
    )
    for path in pages:
        res = client.get(path)
        assert res.status_code == 200
        assert 'name="viewport"' in res.text
        assert 'class="nav-links"' in res.text
        assert "change-this-to-a-random-secret-key" not in res.text
        assert "test-only-jwt-secret-key-at-least-32-chars!" not in res.text
        assert "your-gemini-api-key-here" not in res.text
