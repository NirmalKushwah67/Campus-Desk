from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_password
from app.models.user import User, UserRole


def _create_user(db: Session, email: str, role: UserRole) -> tuple[User, dict[str, str]]:
    user = User(
        full_name=f"{email.split('@')[0].title()}",
        email=email,
        password_hash=hash_password("secret123"),
        role=role.value,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token(subject=str(user.id), role=user.role)
    return user, {"Authorization": f"Bearer {token}"}


def test_students_see_only_their_own_fees_and_complaints(client: TestClient, db_session: Session):
    _, admin_headers = _create_user(db_session, "admin_svc@campus.edu", UserRole.ADMIN)
    stu_a, stu_a_headers = _create_user(db_session, "stua@campus.edu", UserRole.STUDENT)
    stu_b, stu_b_headers = _create_user(db_session, "stub@campus.edu", UserRole.STUDENT)

    # Admin creates fee records for Student A and Student B
    client.post(
        "/admin/fees",
        json={"student_id": stu_a.id, "semester": "Fall 2026", "amount": 1200.0},
        headers=admin_headers,
    )
    client.post(
        "/admin/fees",
        json={"student_id": stu_b.id, "semester": "Fall 2026", "amount": 1500.0, "status": "paid"},
        headers=admin_headers,
    )

    fees_a = client.get("/student/fees", headers=stu_a_headers).json()
    fees_b = client.get("/student/fees", headers=stu_b_headers).json()
    assert len(fees_a) == 1 and fees_a[0]["amount"] == 1200.0
    assert len(fees_b) == 1 and fees_b[0]["amount"] == 1500.0

    # Student A submits a complaint; Student B cannot see it
    c_res = client.post(
        "/student/complaints",
        json={"subject": "WiFi Issue", "message": "Library WiFi is slow."},
        headers=stu_a_headers,
    )
    assert c_res.status_code == 201
    complaint_id = c_res.json()["id"]

    assert len(client.get("/student/complaints", headers=stu_a_headers).json()) == 1
    assert len(client.get("/student/complaints", headers=stu_b_headers).json()) == 0

    # Admin resolves Student A's complaint
    upd = client.patch(
        f"/admin/complaints/{complaint_id}",
        json={"status": "resolved", "admin_reply": "Router restarted."},
        headers=admin_headers,
    )
    assert upd.status_code == 200
    assert upd.json()["status"] == "resolved"


def test_meeting_booking_prevents_double_booking_and_isolates_students(
    client: TestClient, db_session: Session
):
    teacher, teacher_headers = _create_user(db_session, "prof@campus.edu", UserRole.TEACHER)
    _, stu_a_headers = _create_user(db_session, "meet_a@campus.edu", UserRole.STUDENT)
    _, stu_b_headers = _create_user(db_session, "meet_b@campus.edu", UserRole.STUDENT)

    slot = (datetime.now(timezone.utc) + timedelta(days=30)).replace(
        hour=14, minute=0, second=0, microsecond=0
    ).isoformat()

    # Student A books teacher at slot -> 201
    book_a = client.post(
        "/student/meetings",
        json={"teacher_id": teacher.id, "slot_time": slot, "topic": "Thesis review"},
        headers=stu_a_headers,
    )
    assert book_a.status_code == 201
    meeting_id = book_a.json()["id"]

    # Student B tries to book the same teacher at the same slot -> 409 Conflict
    book_b = client.post(
        "/student/meetings",
        json={"teacher_id": teacher.id, "slot_time": slot, "topic": "Doubt clearing"},
        headers=stu_b_headers,
    )
    assert book_b.status_code == 409

    # Student B sees 0 meetings and cannot cancel Student A's meeting
    assert len(client.get("/student/meetings", headers=stu_b_headers).json()) == 0
    assert client.patch(f"/student/meetings/{meeting_id}/cancel", headers=stu_b_headers).status_code == 404

    # Teacher sees the booked meeting
    teacher_meetings = client.get("/teacher/meetings", headers=teacher_headers).json()
    assert len(teacher_meetings) == 1

    # After Student A cancels, Student B can book that slot
    assert client.patch(f"/student/meetings/{meeting_id}/cancel", headers=stu_a_headers).status_code == 200
    rebook_b = client.post(
        "/student/meetings",
        json={"teacher_id": teacher.id, "slot_time": slot, "topic": "Doubt clearing"},
        headers=stu_b_headers,
    )
    assert rebook_b.status_code == 201


def test_student_page_serves_html(client: TestClient):
    res = client.get("/student")
    assert res.status_code == 200
    assert "Student Portal" in res.text


def test_meeting_rejects_past_non_30_min_slots_and_cancelled_reactivation(
    client: TestClient,
    db_session: Session,
):
    import pytest
    from sqlalchemy.exc import IntegrityError
    from datetime import datetime, timezone
    from app.models.services import MeetingBooking

    teacher, teacher_headers = _create_user(db_session, "slot_prof@campus.edu", UserRole.TEACHER)
    stu_a, stu_a_headers = _create_user(db_session, "slot_a@campus.edu", UserRole.STUDENT)
    stu_b, stu_b_headers = _create_user(db_session, "slot_b@campus.edu", UserRole.STUDENT)

    # 1. Past slot rejected (422)
    past_res = client.post(
        "/student/meetings",
        json={"teacher_id": teacher.id, "slot_time": "2020-01-01T10:00:00Z", "topic": "Past"},
        headers=stu_a_headers,
    )
    assert past_res.status_code == 422

    # 2. Non-30-minute slot rejected (422)
    future_day = (datetime.now(timezone.utc) + timedelta(days=31)).replace(second=0, microsecond=0)
    bad_slot = future_day.replace(hour=10, minute=15).isoformat()
    bad_slot_res = client.post(
        "/student/meetings",
        json={"teacher_id": teacher.id, "slot_time": bad_slot, "topic": "Bad minute"},
        headers=stu_a_headers,
    )
    assert bad_slot_res.status_code == 422

    # 3. Valid 30-min slot succeeds, then DB unique index blocks direct duplicate insert
    valid_dt = future_day.replace(hour=10, minute=30)
    valid_slot = valid_dt.isoformat()
    book_a = client.post(
        "/student/meetings",
        json={"teacher_id": teacher.id, "slot_time": valid_slot, "topic": "Valid slot"},
        headers=stu_a_headers,
    )
    assert book_a.status_code == 201
    meeting_a_id = book_a.json()["id"]

    with pytest.raises(IntegrityError):
        db_session.add(
            MeetingBooking(
                student_id=stu_b.id,
                teacher_id=teacher.id,
                slot_time=valid_dt,
                topic="Direct DB overlap",
                status="booked",
            )
        )
        db_session.commit()
    db_session.rollback()

    # 4. Student A cancels, Student B takes the slot, Teacher cannot reactivate Student A's cancelled meeting
    assert client.patch(f"/student/meetings/{meeting_a_id}/cancel", headers=stu_a_headers).status_code == 200
    assert (
        client.post(
            "/student/meetings",
            json={"teacher_id": teacher.id, "slot_time": valid_slot, "topic": "Rebooked"},
            headers=stu_b_headers,
        ).status_code
        == 201
    )
    reactivate = client.patch(
        f"/teacher/meetings/{meeting_a_id}",
        json={"status": "booked"},
        headers=teacher_headers,
    )
    assert reactivate.status_code == 409
