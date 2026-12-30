from datetime import datetime, timezone

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_password
from app.models.admission import AdmissionApplication
from app.models.campus import EventActivity, EventRegistration
from app.models.services import Complaint, FeeRecord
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


def test_public_campus_map_and_locations(client: TestClient):
    loc_res = client.get("/public/locations")
    assert loc_res.status_code == 200
    locations = loc_res.json()
    assert len(locations) >= 1
    assert "phone" in locations[0]
    assert "latitude" in locations[0]
    assert "longitude" in locations[0]

    page_res = client.get("/map")
    assert page_res.status_code == 200
    assert "leaflet" in page_res.text.lower()
    assert "openstreetmap" in page_res.text.lower()


def test_admin_dashboard_aggregates_admissions_complaints_events_and_unpaid_fees(
    client: TestClient,
    db_session: Session,
):
    _, admin_headers = _create_user(db_session, "dash_admin@campus.edu", UserRole.ADMIN)
    student, stu_headers = _create_user(db_session, "dash_stu@campus.edu", UserRole.STUDENT)

    # Non-admins are blocked
    assert client.get("/admin/dashboard").status_code == 401
    assert client.get("/admin/dashboard", headers=stu_headers).status_code == 403

    # Seed 1 pending admission, 1 open complaint, 1 event with 1 signup, 1 unpaid & 1 paid fee
    db_session.add(
        AdmissionApplication(
            tracking_code="ADM-DASH0001",
            full_name="Test Applicant",
            email="app@campus.edu",
            phone="555-0199",
            document_original_name="doc.pdf",
            document_stored_name="uuid.pdf",
            document_content_type="application/pdf",
            document_size=100,
            status="pending",
        )
    )
    db_session.add(
        Complaint(
            student_id=student.id,
            subject="Broken Projector",
            message="Room 202 projector is not working.",
            status="open",
        )
    )
    ev = EventActivity(
        title="Orientation Day",
        kind="event",
        event_date=datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc),
    )
    db_session.add(ev)
    db_session.flush()
    db_session.add(EventRegistration(event_id=ev.id, student_id=student.id))
    db_session.add(FeeRecord(student_id=student.id, semester="Fall 2026", amount=850.0, status="pending"))
    db_session.add(FeeRecord(student_id=student.id, semester="Spring 2026", amount=850.0, status="paid"))
    db_session.commit()

    res = client.get("/admin/dashboard", headers=admin_headers)
    assert res.status_code == 200
    data = res.json()

    assert data["admissions"]["pending"] == 1
    assert data["complaints"]["open"] == 1
    assert data["events"]["total_events"] == 1
    assert data["events"]["total_registrations"] == 1
    assert data["unpaid_fees"]["count"] == 1
    assert data["unpaid_fees"]["total_amount"] == 850.0


def test_admin_can_add_edit_and_delete_map_location(
    client: TestClient,
    db_session: Session,
):
    _, admin_headers = _create_user(db_session, "map_admin@campus.edu", UserRole.ADMIN)

    create_res = client.post(
        "/admin/locations",
        json={
            "name": "Sports Help Desk",
            "building": "Gym Complex",
            "phone": "+1-555-0190",
            "hours": "Mon-Fri 8 AM - 6 PM",
            "latitude": 28.615,
            "longitude": 77.211,
        },
        headers=admin_headers,
    )
    assert create_res.status_code == 201
    loc_id = create_res.json()["id"]

    upd_res = client.patch(
        f"/admin/locations/{loc_id}",
        json={"phone": "+1-555-0199"},
        headers=admin_headers,
    )
    assert upd_res.status_code == 200
    assert upd_res.json()["phone"] == "+1-555-0199"

    assert any(l["phone"] == "+1-555-0199" for l in client.get("/public/locations").json())
    assert client.delete(f"/admin/locations/{loc_id}", headers=admin_headers).status_code == 204
    assert 'id="loc-form"' in client.get("/admin").text
