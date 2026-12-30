from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.security import get_current_user, hash_password, require_roles
from app.db.database import get_db
from app.models.academic import Course, Department, TeacherProfile
from app.models.admission import AdmissionApplication, AdmissionStatus
from app.models.campus import CampusLocation, EventActivity, Notice
from app.models.helpdesk import KBDocument, SupportTicket
from app.models.services import Complaint, ComplaintStatus, FeeRecord, FeeStatus
from app.models.user import User, UserRole
from app.routers.public import serialize_course, serialize_event, serialize_teacher
from app.schemas.academic import (
    CourseCreate,
    CourseResponse,
    CourseUpdate,
    DepartmentCreate,
    DepartmentResponse,
    DepartmentUpdate,
    TeacherCreate,
    TeacherResponse,
    TeacherUpdate,
)
from app.schemas.admission import AdmissionAdminResponse, AdmissionReviewRequest
from app.schemas.campus import (
    CampusLocationCreate,
    CampusLocationResponse,
    CampusLocationUpdate,
    EventCreate,
    EventResponse,
    EventUpdate,
    NoticeCreate,
    NoticeResponse,
    NoticeUpdate,
)
from app.schemas.helpdesk import (
    KBDocumentCreate,
    KBDocumentResponse,
    TicketResponse,
    TicketUpdate,
)
from app.schemas.services import (
    ComplaintReplyUpdate,
    ComplaintResponse,
    FeeCreate,
    FeeResponse,
    FeeUpdate,
)

router = APIRouter(
    prefix="/admin",
    tags=["Admin Management"],
    dependencies=[Depends(require_roles(UserRole.ADMIN))],
)


def _ensure_department_exists(db: Session, department_id: int | None) -> None:
    if department_id is not None and db.get(Department, department_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Department not found")


def _ensure_teacher_exists(db: Session, teacher_id: int | None) -> None:
    if teacher_id is None:
        return
    teacher = db.get(User, teacher_id)
    if teacher is None or teacher.role != UserRole.TEACHER.value:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Teacher not found")


# --- Departments ---


@router.post("/departments", response_model=DepartmentResponse, status_code=status.HTTP_201_CREATED)
def create_department(payload: DepartmentCreate, db: Session = Depends(get_db)) -> Department:
    code = payload.code.strip().upper()
    name = payload.name.strip()
    if db.query(Department).filter((Department.code == code) | (Department.name == name)).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Department already exists")

    dept = Department(name=name, code=code)
    db.add(dept)
    db.commit()
    db.refresh(dept)
    return dept


@router.patch("/departments/{dept_id}", response_model=DepartmentResponse)
def update_department(
    dept_id: int,
    payload: DepartmentUpdate,
    db: Session = Depends(get_db),
) -> Department:
    dept = db.get(Department, dept_id)
    if dept is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Department not found")

    updates = payload.model_dump(exclude_unset=True)
    if "name" in updates and updates["name"] is not None:
        dept.name = updates["name"].strip()
    if "code" in updates and updates["code"] is not None:
        dept.code = updates["code"].strip().upper()

    db.commit()
    db.refresh(dept)
    return dept


@router.delete("/departments/{dept_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_department(dept_id: int, db: Session = Depends(get_db)) -> Response:
    dept = db.get(Department, dept_id)
    if dept is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Department not found")
    db.delete(dept)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Teachers ---


@router.post("/teachers", response_model=TeacherResponse, status_code=status.HTTP_201_CREATED)
def create_teacher(payload: TeacherCreate, db: Session = Depends(get_db)) -> TeacherResponse:
    email = payload.email.lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )
    _ensure_department_exists(db, payload.department_id)

    user = User(
        full_name=payload.full_name.strip(),
        email=email,
        password_hash=hash_password(payload.password),
        role=UserRole.TEACHER.value,
    )
    db.add(user)
    db.flush()

    profile = TeacherProfile(
        user_id=user.id,
        department_id=payload.department_id,
        designation=payload.designation.strip(),
        qualification=payload.qualification,
        office_room=payload.office_room,
        bio=payload.bio,
    )
    db.add(profile)
    db.commit()

    saved = (
        db.query(TeacherProfile)
        .options(joinedload(TeacherProfile.user), joinedload(TeacherProfile.department))
        .filter(TeacherProfile.id == profile.id)
        .first()
    )
    return serialize_teacher(saved)


@router.patch("/teachers/{teacher_id}", response_model=TeacherResponse)
def update_teacher(
    teacher_id: int,
    payload: TeacherUpdate,
    db: Session = Depends(get_db),
) -> TeacherResponse:
    profile = (
        db.query(TeacherProfile)
        .options(joinedload(TeacherProfile.user), joinedload(TeacherProfile.department))
        .filter(TeacherProfile.user_id == teacher_id)
        .first()
    )
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Teacher not found")

    updates = payload.model_dump(exclude_unset=True)
    if "department_id" in updates:
        _ensure_department_exists(db, updates["department_id"])

    if "full_name" in updates and updates["full_name"] is not None:
        profile.user.full_name = updates["full_name"].strip()
    if "email" in updates and updates["email"] is not None:
        new_email = updates["email"].lower()
        existing = db.query(User).filter(User.email == new_email, User.id != teacher_id).first()
        if existing:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already in use")
        profile.user.email = new_email

    for field in ("department_id", "designation", "qualification", "office_room", "bio"):
        if field in updates:
            value = updates[field]
            if field == "designation" and value is not None:
                value = value.strip()
            setattr(profile, field, value)

    db.commit()
    db.refresh(profile)
    return serialize_teacher(profile)


@router.delete("/teachers/{teacher_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_teacher(teacher_id: int, db: Session = Depends(get_db)) -> Response:
    user = db.get(User, teacher_id)
    if user is None or user.role != UserRole.TEACHER.value:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Teacher not found")
    profile = db.query(TeacherProfile).filter(TeacherProfile.user_id == teacher_id).first()
    if profile is not None:
        db.delete(profile)
    db.delete(user)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Courses ---


@router.post("/courses", response_model=CourseResponse, status_code=status.HTTP_201_CREATED)
def create_course(payload: CourseCreate, db: Session = Depends(get_db)) -> CourseResponse:
    code = payload.code.strip().upper()
    if db.query(Course).filter(Course.code == code).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Course code already exists")

    _ensure_department_exists(db, payload.department_id)
    _ensure_teacher_exists(db, payload.teacher_id)

    course = Course(
        title=payload.title.strip(),
        code=code,
        description=payload.description,
        semester=payload.semester,
        credits=payload.credits,
        department_id=payload.department_id,
        teacher_id=payload.teacher_id,
    )
    db.add(course)
    db.commit()

    saved = (
        db.query(Course)
        .options(joinedload(Course.department), joinedload(Course.teacher))
        .filter(Course.id == course.id)
        .first()
    )
    return serialize_course(saved)


@router.patch("/courses/{course_id}", response_model=CourseResponse)
def update_course(
    course_id: int,
    payload: CourseUpdate,
    db: Session = Depends(get_db),
) -> CourseResponse:
    course = (
        db.query(Course)
        .options(joinedload(Course.department), joinedload(Course.teacher))
        .filter(Course.id == course_id)
        .first()
    )
    if course is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found")

    updates = payload.model_dump(exclude_unset=True)
    if "department_id" in updates:
        _ensure_department_exists(db, updates["department_id"])
    if "teacher_id" in updates:
        _ensure_teacher_exists(db, updates["teacher_id"])
    if "code" in updates and updates["code"] is not None:
        updates["code"] = updates["code"].strip().upper()
    if "title" in updates and updates["title"] is not None:
        updates["title"] = updates["title"].strip()

    for field, value in updates.items():
        setattr(course, field, value)

    db.commit()
    db.refresh(course)
    return serialize_course(course)


@router.delete("/courses/{course_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_course(course_id: int, db: Session = Depends(get_db)) -> Response:
    course = db.get(Course, course_id)
    if course is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found")
    db.delete(course)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Admissions ---


def _serialize_admission_admin(app_row: AdmissionApplication) -> AdmissionAdminResponse:
    return AdmissionAdminResponse(
        id=app_row.id,
        tracking_code=app_row.tracking_code,
        full_name=app_row.full_name,
        email=app_row.email,
        phone=app_row.phone,
        course_id=app_row.course_id,
        course_title=app_row.course.title if app_row.course else None,
        statement=app_row.statement,
        document_original_name=app_row.document_original_name,
        document_content_type=app_row.document_content_type,
        document_size=app_row.document_size,
        status=app_row.status,
        admin_remarks=app_row.admin_remarks,
        created_at=app_row.created_at,
        reviewed_at=app_row.reviewed_at,
    )


@router.get("/admissions", response_model=list[AdmissionAdminResponse])
def list_admissions(
    status_filter: str | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
) -> list[AdmissionAdminResponse]:
    """List admission applications for admin review."""
    query = db.query(AdmissionApplication).options(joinedload(AdmissionApplication.course))
    if status_filter:
        query = query.filter(AdmissionApplication.status == status_filter)
    rows = query.order_by(AdmissionApplication.created_at.desc()).all()
    return [_serialize_admission_admin(r) for r in rows]


@router.patch("/admissions/{application_id}/review", response_model=AdmissionAdminResponse)
def review_admission(
    application_id: int,
    payload: AdmissionReviewRequest,
    current_admin: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AdmissionAdminResponse:
    """Approve or reject an admission application."""
    app_row = (
        db.query(AdmissionApplication)
        .options(joinedload(AdmissionApplication.course))
        .filter(AdmissionApplication.id == application_id)
        .first()
    )
    if app_row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found")

    app_row.status = payload.status
    app_row.admin_remarks = payload.admin_remarks
    app_row.reviewed_by = current_admin.id
    app_row.reviewed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(app_row)
    return _serialize_admission_admin(app_row)


@router.get("/admissions/{application_id}/document")
def download_admission_document(
    application_id: int,
    db: Session = Depends(get_db),
) -> FileResponse:
    """Download a private uploaded admission document (admin-only)."""
    app_row = db.get(AdmissionApplication, application_id)
    if app_row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found")

    settings = get_settings()
    file_path = Path(settings.upload_dir) / "admissions" / app_row.document_stored_name
    if not file_path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document file missing")

    return FileResponse(
        path=file_path,
        media_type=app_row.document_content_type,
        filename=app_row.document_original_name,
    )


# --- Notices ---


@router.post("/notices", response_model=NoticeResponse, status_code=status.HTTP_201_CREATED)
def create_notice(
    payload: NoticeCreate,
    current_admin: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Notice:
    notice = Notice(
        title=payload.title.strip(),
        content=payload.content.strip(),
        target_role=payload.target_role,
        created_by=current_admin.id,
    )
    db.add(notice)
    db.commit()
    db.refresh(notice)
    return notice


@router.patch("/notices/{notice_id}", response_model=NoticeResponse)
def update_notice(
    notice_id: int,
    payload: NoticeUpdate,
    db: Session = Depends(get_db),
) -> Notice:
    notice = db.get(Notice, notice_id)
    if notice is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notice not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        if isinstance(value, str):
            value = value.strip()
        setattr(notice, field, value)
    db.commit()
    db.refresh(notice)
    return notice


@router.delete("/notices/{notice_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_notice(notice_id: int, db: Session = Depends(get_db)) -> Response:
    notice = db.get(Notice, notice_id)
    if notice is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notice not found")
    db.delete(notice)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Events & Activities ---


@router.post("/events", response_model=EventResponse, status_code=status.HTTP_201_CREATED)
def create_event(
    payload: EventCreate,
    current_admin: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EventResponse:
    event = EventActivity(
        title=payload.title.strip(),
        kind=payload.kind,
        description=payload.description.strip() if payload.description else None,
        location=payload.location.strip() if payload.location else None,
        event_date=payload.event_date,
        max_participants=payload.max_participants,
        created_by=current_admin.id,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return serialize_event(event)


@router.patch("/events/{event_id}", response_model=EventResponse)
def update_event(
    event_id: int,
    payload: EventUpdate,
    db: Session = Depends(get_db),
) -> EventResponse:
    event = (
        db.query(EventActivity)
        .options(joinedload(EventActivity.registrations))
        .filter(EventActivity.id == event_id)
        .first()
    )
    if event is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")

    for field, value in payload.model_dump(exclude_unset=True).items():
        if isinstance(value, str):
            value = value.strip()
        setattr(event, field, value)

    db.commit()
    db.refresh(event)
    return serialize_event(event)


@router.delete("/events/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_event(event_id: int, db: Session = Depends(get_db)) -> Response:
    event = db.get(EventActivity, event_id)
    if event is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")
    db.delete(event)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Students List (for admin fee assignment) ---


@router.get("/students")
def list_students(db: Session = Depends(get_db)) -> list[dict[str, object]]:
    """List registered student accounts for admin management."""
    students = (
        db.query(User)
        .filter(User.role == UserRole.STUDENT.value)
        .order_by(User.full_name.asc())
        .all()
    )
    return [{"id": s.id, "full_name": s.full_name, "email": s.email} for s in students]


# --- Fee Records (no real payments) ---


def _serialize_fee_admin(fee: FeeRecord) -> FeeResponse:
    return FeeResponse(
        id=fee.id,
        student_id=fee.student_id,
        student_name=fee.student.full_name if fee.student else None,
        semester=fee.semester,
        amount=fee.amount,
        description=fee.description,
        status=fee.status,
        due_date=fee.due_date,
        paid_at=fee.paid_at,
        created_at=fee.created_at,
    )


@router.get("/fees", response_model=list[FeeResponse])
def list_all_fees(db: Session = Depends(get_db)) -> list[FeeResponse]:
    rows = (
        db.query(FeeRecord)
        .options(joinedload(FeeRecord.student))
        .order_by(FeeRecord.created_at.desc())
        .all()
    )
    return [_serialize_fee_admin(r) for r in rows]


@router.post("/fees", response_model=FeeResponse, status_code=status.HTTP_201_CREATED)
def create_fee_record(payload: FeeCreate, db: Session = Depends(get_db)) -> FeeResponse:
    student = db.get(User, payload.student_id)
    if student is None or student.role != UserRole.STUDENT.value:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")

    fee = FeeRecord(
        student_id=payload.student_id,
        semester=payload.semester.strip(),
        amount=payload.amount,
        description=payload.description.strip() if payload.description else None,
        due_date=payload.due_date,
        status=payload.status,
        paid_at=datetime.now(timezone.utc) if payload.status == FeeStatus.PAID.value else None,
    )
    db.add(fee)
    db.commit()
    saved = (
        db.query(FeeRecord)
        .options(joinedload(FeeRecord.student))
        .filter(FeeRecord.id == fee.id)
        .first()
    )
    return _serialize_fee_admin(saved)


@router.patch("/fees/{fee_id}", response_model=FeeResponse)
def update_fee_record(
    fee_id: int,
    payload: FeeUpdate,
    db: Session = Depends(get_db),
) -> FeeResponse:
    fee = (
        db.query(FeeRecord)
        .options(joinedload(FeeRecord.student))
        .filter(FeeRecord.id == fee_id)
        .first()
    )
    if fee is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Fee record not found")

    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        if isinstance(value, str):
            value = value.strip()
        setattr(fee, field, value)

    if updates.get("status") == FeeStatus.PAID.value and fee.paid_at is None:
        fee.paid_at = datetime.now(timezone.utc)
    elif updates.get("status") == FeeStatus.PENDING.value:
        fee.paid_at = None

    db.commit()
    db.refresh(fee)
    return _serialize_fee_admin(fee)


@router.delete("/fees/{fee_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_fee_record(fee_id: int, db: Session = Depends(get_db)) -> Response:
    fee = db.get(FeeRecord, fee_id)
    if fee is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Fee record not found")
    db.delete(fee)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Complaints ---


def _serialize_complaint_admin(c: Complaint) -> ComplaintResponse:
    return ComplaintResponse(
        id=c.id,
        student_id=c.student_id,
        student_name=c.student.full_name if c.student else None,
        subject=c.subject,
        message=c.message,
        status=c.status,
        admin_reply=c.admin_reply,
        created_at=c.created_at,
        resolved_at=c.resolved_at,
    )


@router.get("/complaints", response_model=list[ComplaintResponse])
def list_all_complaints(db: Session = Depends(get_db)) -> list[ComplaintResponse]:
    rows = (
        db.query(Complaint)
        .options(joinedload(Complaint.student))
        .order_by(Complaint.created_at.desc())
        .all()
    )
    return [_serialize_complaint_admin(r) for r in rows]


@router.patch("/complaints/{complaint_id}", response_model=ComplaintResponse)
def reply_to_complaint(
    complaint_id: int,
    payload: ComplaintReplyUpdate,
    db: Session = Depends(get_db),
) -> ComplaintResponse:
    complaint = (
        db.query(Complaint)
        .options(joinedload(Complaint.student))
        .filter(Complaint.id == complaint_id)
        .first()
    )
    if complaint is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Complaint not found")

    complaint.status = payload.status
    if payload.admin_reply is not None:
        complaint.admin_reply = payload.admin_reply.strip()
    if payload.status == ComplaintStatus.RESOLVED.value:
        complaint.resolved_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(complaint)
    return _serialize_complaint_admin(complaint)


# --- AI Help Desk Knowledge Base & Tickets ---


@router.get("/kb", response_model=list[KBDocumentResponse])
def list_kb_documents(db: Session = Depends(get_db)) -> list[KBDocument]:
    return db.query(KBDocument).order_by(KBDocument.updated_at.desc()).all()


@router.post("/kb", response_model=KBDocumentResponse, status_code=status.HTTP_201_CREATED)
def create_kb_document(payload: KBDocumentCreate, db: Session = Depends(get_db)) -> KBDocument:
    doc = KBDocument(
        title=payload.title.strip(),
        content=payload.content.strip(),
        category=payload.category.strip().lower(),
        is_public=payload.is_public,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return doc


@router.delete("/kb/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_kb_document(doc_id: int, db: Session = Depends(get_db)) -> Response:
    doc = db.get(KBDocument, doc_id)
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="KB document not found")
    db.delete(doc)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/tickets", response_model=list[TicketResponse])
def list_all_tickets(db: Session = Depends(get_db)) -> list[TicketResponse]:
    rows = db.query(SupportTicket).order_by(SupportTicket.created_at.desc()).all()
    return [
        TicketResponse(
            id=t.id,
            user_id=t.user_id,
            visitor_email=t.visitor_email,
            subject=t.subject,
            message=t.message,
            status=t.status,
            admin_reply=t.admin_reply,
            created_at=t.created_at,
        )
        for t in rows
    ]


@router.patch("/tickets/{ticket_id}", response_model=TicketResponse)
def update_ticket(
    ticket_id: int,
    payload: TicketUpdate,
    db: Session = Depends(get_db),
) -> TicketResponse:
    ticket = db.get(SupportTicket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found")
    ticket.status = payload.status
    if payload.admin_reply is not None:
        ticket.admin_reply = payload.admin_reply.strip()
    db.commit()
    db.refresh(ticket)
    return TicketResponse(
        id=ticket.id,
        user_id=ticket.user_id,
        visitor_email=ticket.visitor_email,
        subject=ticket.subject,
        message=ticket.message,
        status=ticket.status,
        admin_reply=ticket.admin_reply,
        created_at=ticket.created_at,
    )


# --- Campus Map Locations ---


@router.post("/locations", response_model=CampusLocationResponse, status_code=status.HTTP_201_CREATED)
def create_campus_location(
    payload: CampusLocationCreate,
    db: Session = Depends(get_db),
) -> CampusLocation:
    loc = CampusLocation(
        name=payload.name.strip(),
        building=payload.building.strip(),
        phone=payload.phone.strip(),
        hours=payload.hours.strip(),
        latitude=payload.latitude,
        longitude=payload.longitude,
    )
    db.add(loc)
    db.commit()
    db.refresh(loc)
    return loc


@router.patch("/locations/{location_id}", response_model=CampusLocationResponse)
def update_campus_location(
    location_id: int,
    payload: CampusLocationUpdate,
    db: Session = Depends(get_db),
) -> CampusLocation:
    loc = db.get(CampusLocation, location_id)
    if loc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Location not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        if isinstance(value, str):
            value = value.strip()
        setattr(loc, field, value)
    db.commit()
    db.refresh(loc)
    return loc


@router.delete("/locations/{location_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_campus_location(location_id: int, db: Session = Depends(get_db)) -> Response:
    loc = db.get(CampusLocation, location_id)
    if loc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Location not found")
    db.delete(loc)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Admin Dashboard ---


@router.get("/dashboard")
def get_admin_dashboard(db: Session = Depends(get_db)) -> dict[str, object]:
    """Return summary metrics and actionable lists for admissions, complaints, events, and unpaid fees."""
    all_admissions = (
        db.query(AdmissionApplication)
        .options(joinedload(AdmissionApplication.course))
        .order_by(AdmissionApplication.created_at.desc())
        .all()
    )
    pending_admissions = [
        _serialize_admission_admin(a)
        for a in all_admissions
        if a.status == AdmissionStatus.PENDING.value
    ]

    all_complaints = (
        db.query(Complaint)
        .options(joinedload(Complaint.student))
        .order_by(Complaint.created_at.desc())
        .all()
    )
    open_complaints = [
        _serialize_complaint_admin(c)
        for c in all_complaints
        if c.status != ComplaintStatus.RESOLVED.value
    ]

    all_events = (
        db.query(EventActivity)
        .options(joinedload(EventActivity.registrations))
        .order_by(EventActivity.event_date.asc())
        .all()
    )
    event_summaries = [serialize_event(ev) for ev in all_events]

    unpaid_fees = (
        db.query(FeeRecord)
        .options(joinedload(FeeRecord.student))
        .filter(FeeRecord.status == FeeStatus.PENDING.value)
        .order_by(FeeRecord.created_at.desc())
        .all()
    )

    return {
        "admissions": {
            "total": len(all_admissions),
            "pending": len(pending_admissions),
            "approved": sum(1 for a in all_admissions if a.status == AdmissionStatus.APPROVED.value),
            "rejected": sum(1 for a in all_admissions if a.status == AdmissionStatus.REJECTED.value),
            "pending_items": pending_admissions,
        },
        "complaints": {
            "total": len(all_complaints),
            "open": sum(1 for c in all_complaints if c.status == ComplaintStatus.OPEN.value),
            "in_progress": sum(
                1 for c in all_complaints if c.status == ComplaintStatus.IN_PROGRESS.value
            ),
            "resolved": sum(1 for c in all_complaints if c.status == ComplaintStatus.RESOLVED.value),
            "open_items": open_complaints,
        },
        "events": {
            "total_events": len(all_events),
            "total_registrations": sum(len(ev.registrations or []) for ev in all_events),
            "items": event_summaries,
        },
        "unpaid_fees": {
            "count": len(unpaid_fees),
            "total_amount": round(sum(f.amount for f in unpaid_fees), 2),
            "items": [_serialize_fee_admin(f) for f in unpaid_fees],
        },
    }
