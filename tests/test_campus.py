from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_password
from app.models.user import User, UserRole


def _auth_headers(db: Session, email: str, role: UserRole) -> dict[str, str]:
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


def test_admin_manages_notices_and_events(client: TestClient, db_session: Session):
    admin_headers = _auth_headers(db_session, "admin@campus.edu", UserRole.ADMIN)
    student_headers = _auth_headers(db_session, "student@campus.edu", UserRole.STUDENT)

    # Student cannot create notices or events
    assert (
        client.post(
            "/admin/notices",
            json={"title": "Test", "content": "Body"},
            headers=student_headers,
        ).status_code
        == 403
    )

    # Admin creates a notice
    notice_res = client.post(
        "/admin/notices",
        json={"title": "Exam Schedule", "content": "Midterms start Monday", "target_role": "student"},
        headers=admin_headers,
    )
    assert notice_res.status_code == 201
    notice_id = notice_res.json()["id"]

    # Visitor does not see student-only notice; student does
    assert len(client.get("/public/notices").json()) == 0
    assert len(client.get("/public/notices", headers=student_headers).json()) == 1

    # Admin updates & deletes notice
    assert (
        client.patch(
            f"/admin/notices/{notice_id}",
            json={"target_role": "all"},
            headers=admin_headers,
        ).status_code
        == 200
    )
    assert len(client.get("/public/notices").json()) == 1
    assert client.delete(f"/admin/notices/{notice_id}", headers=admin_headers).status_code == 204


def test_student_can_signup_once_and_cannot_signup_twice(client: TestClient, db_session: Session):
    admin_headers = _auth_headers(db_session, "admin2@campus.edu", UserRole.ADMIN)
    student_headers = _auth_headers(db_session, "stu2@campus.edu", UserRole.STUDENT)
    teacher_headers = _auth_headers(db_session, "teach2@campus.edu", UserRole.TEACHER)

    # Admin creates an activity
    future_event_date = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
    ev_res = client.post(
        "/admin/events",
        json={
            "title": "Coding Hackathon",
            "kind": "activity",
            "description": "24-hour campus hackathon",
            "location": "Main Auditorium",
            "event_date": future_event_date,
        },
        headers=admin_headers,
    )
    assert ev_res.status_code == 201
    event_id = ev_res.json()["id"]

    # Visitor & teacher cannot sign up
    assert client.post(f"/student/events/{event_id}/signup").status_code == 401
    assert (
        client.post(f"/student/events/{event_id}/signup", headers=teacher_headers).status_code == 403
    )

    # Student signs up once -> 201
    first = client.post(f"/student/events/{event_id}/signup", headers=student_headers)
    assert first.status_code == 201

    # Student tries to sign up twice -> 409 Conflict
    second = client.post(f"/student/events/{event_id}/signup", headers=student_headers)
    assert second.status_code == 409

    # Public events shows registration_count=1 and is_registered=True for student
    events = client.get("/public/events?kind=activity", headers=student_headers).json()
    assert len(events) == 1
    assert events[0]["registration_count"] == 1
    assert events[0]["is_registered"] is True

    # Student's own list shows the signed-up event
    my_events = client.get("/student/events", headers=student_headers).json()
    assert len(my_events) == 1
    assert my_events[0]["id"] == event_id


def test_events_page_serves_html(client: TestClient):
    res = client.get("/events")
    assert res.status_code == 200
    assert "Events" in res.text


def test_student_cannot_signup_for_past_event(client: TestClient, db_session: Session):
    admin_headers = _auth_headers(db_session, "admin_past@campus.edu", UserRole.ADMIN)
    student_headers = _auth_headers(db_session, "stu_past@campus.edu", UserRole.STUDENT)

    ev_res = client.post(
        "/admin/events",
        json={
            "title": "Past Seminar",
            "kind": "event",
            "event_date": "2020-01-01T10:00:00Z",
        },
        headers=admin_headers,
    )
    assert ev_res.status_code == 201
    event_id = ev_res.json()["id"]

    signup_res = client.post(f"/student/events/{event_id}/signup", headers=student_headers)
    assert signup_res.status_code == 400
    assert "past" in signup_res.json()["detail"].lower()
