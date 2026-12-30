from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_password
from app.models.user import User, UserRole


def _create_user_and_headers(db: Session, email: str, role: UserRole) -> dict[str, str]:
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


def test_non_admin_cannot_modify_courses_or_teachers(client: TestClient, db_session: Session):
    student_headers = _create_user_and_headers(db_session, "stu@example.com", UserRole.STUDENT)

    # Visitor (no token) -> 401
    assert client.post("/admin/departments", json={"name": "Math", "code": "MTH"}).status_code == 401
    # Student -> 403
    assert (
        client.post(
            "/admin/courses",
            json={"title": "Algebra", "code": "MTH101"},
            headers=student_headers,
        ).status_code
        == 403
    )


def test_admin_crud_and_public_search(client: TestClient, db_session: Session):
    admin_headers = _create_user_and_headers(db_session, "admin@example.com", UserRole.ADMIN)

    # 1. Create Department
    dept_res = client.post(
        "/admin/departments",
        json={"name": "Computer Science", "code": "cs"},
        headers=admin_headers,
    )
    assert dept_res.status_code == 201
    dept_id = dept_res.json()["id"]
    assert dept_res.json()["code"] == "CS"

    # 2. Create Teacher
    teacher_res = client.post(
        "/admin/teachers",
        json={
            "full_name": "Dr. Grace Hopper",
            "email": "grace@campus.edu",
            "department_id": dept_id,
            "designation": "Professor",
            "qualification": "Ph.D. in CS",
            "office_room": "B-101",
        },
        headers=admin_headers,
    )
    assert teacher_res.status_code == 201
    teacher_id = teacher_res.json()["id"]
    assert teacher_res.json()["department_name"] == "Computer Science"

    # 3. Create Course
    course_res = client.post(
        "/admin/courses",
        json={
            "title": "Data Structures",
            "code": "cs201",
            "description": "Trees, graphs, and algorithms",
            "semester": 3,
            "credits": 4,
            "department_id": dept_id,
            "teacher_id": teacher_id,
        },
        headers=admin_headers,
    )
    assert course_res.status_code == 201
    course_id = course_res.json()["id"]
    assert course_res.json()["teacher_name"] == "Dr. Grace Hopper"

    # 4. Everyone (visitor without token) can view & search
    courses_search = client.get("/public/courses?q=algorithms")
    assert courses_search.status_code == 200
    assert len(courses_search.json()) == 1
    assert courses_search.json()[0]["code"] == "CS201"

    teachers_search = client.get("/public/teachers?q=Hopper")
    assert teachers_search.status_code == 200
    assert len(teachers_search.json()) == 1
    assert teachers_search.json()[0]["full_name"] == "Dr. Grace Hopper"

    # 5. Admin edits course & teacher
    upd_course = client.patch(
        f"/admin/courses/{course_id}",
        json={"title": "Advanced Data Structures"},
        headers=admin_headers,
    )
    assert upd_course.status_code == 200
    assert upd_course.json()["title"] == "Advanced Data Structures"

    upd_teacher = client.patch(
        f"/admin/teachers/{teacher_id}",
        json={"office_room": "B-205"},
        headers=admin_headers,
    )
    assert upd_teacher.status_code == 200
    assert upd_teacher.json()["office_room"] == "B-205"

    # 6. Admin deletes course & teacher
    assert client.delete(f"/admin/courses/{course_id}", headers=admin_headers).status_code == 204
    assert client.get(f"/public/courses/{course_id}").status_code == 404

    assert client.delete(f"/admin/teachers/{teacher_id}", headers=admin_headers).status_code == 204
    assert client.get(f"/public/teachers/{teacher_id}").status_code == 404
