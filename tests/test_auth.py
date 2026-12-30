from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.user import User


def test_visitor_can_browse_without_login(client: TestClient):
    res = client.get("/public/browse")
    assert res.status_code == 200
    assert res.json()["role"] == "visitor"


def test_register_student_hashes_password(client: TestClient, db_session: Session):
    res = client.post(
        "/auth/register",
        json={
            "full_name": "Alice Student",
            "email": "Alice@Example.com",
            "password": "secret123",
        },
    )
    assert res.status_code == 201
    data = res.json()
    assert data["email"] == "alice@example.com"
    assert data["role"] == "student"
    assert "password_hash" not in data

    user = db_session.query(User).filter(User.email == "alice@example.com").first()
    assert user is not None
    assert user.password_hash != "secret123"


def test_public_registration_rejects_teacher_and_admin_roles(client: TestClient):
    for forbidden_role in ("teacher", "admin"):
        res = client.post(
            "/auth/register",
            json={
                "full_name": "Blocked User",
                "email": f"{forbidden_role}@example.com",
                "password": "secret123",
                "role": forbidden_role,
            },
        )
        assert res.status_code == 422


def test_duplicate_email_registration_fails(client: TestClient):
    payload = {
        "full_name": "Bob Student",
        "email": "bob@example.com",
        "password": "secret123",
    }
    assert client.post("/auth/register", json=payload).status_code == 201
    dup = client.post("/auth/register", json=payload)
    assert dup.status_code == 409


def test_login_and_authenticated_routes(client: TestClient):
    client.post(
        "/auth/register",
        json={
            "full_name": "Cara Student",
            "email": "cara@example.com",
            "password": "mypassword",
        },
    )

    bad_login = client.post(
        "/auth/login",
        json={"email": "cara@example.com", "password": "wrongpassword"},
    )
    assert bad_login.status_code == 401

    login_res = client.post(
        "/auth/login",
        json={"email": "cara@example.com", "password": "mypassword"},
    )
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]

    assert client.get("/auth/me").status_code == 401

    me_res = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_res.status_code == 200
    assert me_res.json()["email"] == "cara@example.com"
    assert me_res.json()["role"] == "student"

    browse_res = client.get(
        "/public/browse",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert browse_res.status_code == 200
    assert browse_res.json()["role"] == "student"


def test_repeated_failed_logins_are_rate_limited(client: TestClient):
    client.post(
        "/auth/register",
        json={
            "full_name": "Rate Limit Student",
            "email": "ratelimit@example.com",
            "password": "correctpassword",
        },
    )

    for _ in range(5):
        res = client.post(
            "/auth/login",
            json={"email": "ratelimit@example.com", "password": "wrong"},
        )
        assert res.status_code == 401

    blocked = client.post(
        "/auth/login",
        json={"email": "ratelimit@example.com", "password": "correctpassword"},
    )
    assert blocked.status_code == 429
    assert "too many failed login attempts" in blocked.json()["detail"].lower()
