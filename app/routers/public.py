from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.core.security import get_current_user_optional
from app.db.database import get_db
from app.models.academic import Course, Department, TeacherProfile
from app.models.campus import CampusLocation, EventActivity, Notice
from app.models.user import User
from app.schemas.academic import CourseResponse, DepartmentResponse, TeacherResponse
from app.schemas.campus import CampusLocationResponse, EventResponse, NoticeResponse

router = APIRouter(prefix="/public", tags=["Public / Browse & Search"])


def serialize_teacher(profile: TeacherProfile) -> TeacherResponse:
    """Convert a TeacherProfile + User into a TeacherResponse."""
    return TeacherResponse(
        id=profile.user.id,
        full_name=profile.user.full_name,
        email=profile.user.email,
        department_id=profile.department_id,
        department_name=profile.department.name if profile.department else None,
        designation=profile.designation,
        qualification=profile.qualification,
        office_room=profile.office_room,
        bio=profile.bio,
    )


def serialize_course(course: Course) -> CourseResponse:
    """Convert a Course ORM object into a CourseResponse."""
    return CourseResponse(
        id=course.id,
        title=course.title,
        code=course.code,
        description=course.description,
        semester=course.semester,
        credits=course.credits,
        department_id=course.department_id,
        department_name=course.department.name if course.department else None,
        teacher_id=course.teacher_id,
        teacher_name=course.teacher.full_name if course.teacher else None,
    )


def serialize_event(event: EventActivity, current_user_id: int | None = None) -> EventResponse:
    """Convert an EventActivity ORM object into an EventResponse."""
    registrations = event.registrations or []
    is_registered = (
        any(reg.student_id == current_user_id for reg in registrations)
        if current_user_id is not None
        else False
    )
    return EventResponse(
        id=event.id,
        title=event.title,
        kind=event.kind,
        description=event.description,
        location=event.location,
        event_date=event.event_date,
        max_participants=event.max_participants,
        registration_count=len(registrations),
        is_registered=is_registered,
        created_at=event.created_at,
    )


@router.get("/browse")
def browse_campus_info(
    current_user: User | None = Depends(get_current_user_optional),
) -> dict[str, str]:
    """Allow visitors (and logged-in users) to browse public campus information."""
    role = current_user.role if current_user is not None else "visitor"
    return {
        "role": role,
        "message": "Welcome! Public college information is open to visitors.",
    }


@router.get("/departments", response_model=list[DepartmentResponse])
def list_departments(db: Session = Depends(get_db)) -> list[Department]:
    """List all academic departments."""
    return db.query(Department).order_by(Department.name.asc()).all()


@router.get("/courses", response_model=list[CourseResponse])
def search_courses(
    q: str | None = Query(default=None, description="Search by course title, code, or description"),
    semester: int | None = Query(default=None, ge=1, le=12),
    department_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[CourseResponse]:
    """View and search courses (accessible to everyone)."""
    query = db.query(Course).options(joinedload(Course.department), joinedload(Course.teacher))

    if q and q.strip():
        pattern = f"%{q.strip()}%"
        query = query.filter(
            or_(
                Course.title.ilike(pattern),
                Course.code.ilike(pattern),
                Course.description.ilike(pattern),
            )
        )
    if semester is not None:
        query = query.filter(Course.semester == semester)
    if department_id is not None:
        query = query.filter(Course.department_id == department_id)

    courses = query.order_by(Course.code.asc()).all()
    return [serialize_course(c) for c in courses]


@router.get("/courses/{course_id}", response_model=CourseResponse)
def get_course(course_id: int, db: Session = Depends(get_db)) -> CourseResponse:
    """View a single course by ID."""
    course = (
        db.query(Course)
        .options(joinedload(Course.department), joinedload(Course.teacher))
        .filter(Course.id == course_id)
        .first()
    )
    if course is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found")
    return serialize_course(course)


@router.get("/teachers", response_model=list[TeacherResponse])
def search_teachers(
    q: str | None = Query(default=None, description="Search by name, designation, or qualification"),
    department_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[TeacherResponse]:
    """View and search teachers (accessible to everyone)."""
    query = (
        db.query(TeacherProfile)
        .join(TeacherProfile.user)
        .options(joinedload(TeacherProfile.user), joinedload(TeacherProfile.department))
    )

    if q and q.strip():
        pattern = f"%{q.strip()}%"
        query = query.filter(
            or_(
                User.full_name.ilike(pattern),
                TeacherProfile.designation.ilike(pattern),
                TeacherProfile.qualification.ilike(pattern),
                TeacherProfile.bio.ilike(pattern),
            )
        )
    if department_id is not None:
        query = query.filter(TeacherProfile.department_id == department_id)

    profiles = query.order_by(User.full_name.asc()).all()
    return [serialize_teacher(p) for p in profiles]


@router.get("/teachers/{teacher_id}", response_model=TeacherResponse)
def get_teacher(teacher_id: int, db: Session = Depends(get_db)) -> TeacherResponse:
    """View a single teacher's details by user ID."""
    profile = (
        db.query(TeacherProfile)
        .options(joinedload(TeacherProfile.user), joinedload(TeacherProfile.department))
        .filter(TeacherProfile.user_id == teacher_id)
        .first()
    )
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Teacher not found")
    return serialize_teacher(profile)


@router.get("/notices", response_model=list[NoticeResponse])
def list_notices(
    current_user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
) -> list[Notice]:
    """View campus notices visible to the current role (or visitor)."""
    query = db.query(Notice)
    if current_user is None:
        query = query.filter(Notice.target_role.in_(["all", "visitor"]))
    elif current_user.role != "admin":
        query = query.filter(Notice.target_role.in_(["all", "visitor", current_user.role]))
    return query.order_by(Notice.created_at.desc()).all()


@router.get("/events", response_model=list[EventResponse])
def list_events_and_activities(
    kind: str | None = Query(default=None, pattern="^(event|activity)$"),
    current_user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
) -> list[EventResponse]:
    """View campus events and student activities."""
    query = db.query(EventActivity).options(joinedload(EventActivity.registrations))
    if kind is not None:
        query = query.filter(EventActivity.kind == kind)
    events = query.order_by(EventActivity.event_date.asc()).all()
    user_id = current_user.id if current_user is not None else None
    return [serialize_event(ev, user_id) for ev in events]


DEFAULT_HELP_DESKS = [
    CampusLocationResponse(
        id=1,
        name="IPS Academy - Main & IES Admission Help Desk",
        building="Knowledge Village, Rajendra Nagar, A.B. Road, Indore - 452012",
        phone="0731-4014601",
        hours="Mon-Sat 9:00 AM - 5:00 PM",
        latitude=22.6547,
        longitude=75.8260,
    ),
    CampusLocationResponse(
        id=2,
        name="IPS Academy - School of Computers (SOC) Help Desk",
        building="SOC Block, Rajendra Nagar, Indore",
        phone="0731-4014563",
        hours="Mon-Sat 9:00 AM - 5:00 PM",
        latitude=22.6552,
        longitude=75.8268,
    ),
    CampusLocationResponse(
        id=3,
        name="IPS Academy - College of Commerce Help Desk",
        building="Commerce Wing, Rajendra Nagar, Indore",
        phone="0731-4014515",
        hours="Mon-Sat 9:00 AM - 4:30 PM",
        latitude=22.6542,
        longitude=75.8253,
    ),
    CampusLocationResponse(
        id=4,
        name="IPS Academy - College of Pharmacy Help Desk",
        building="Pharmacy Block, Rajendra Nagar, Indore",
        phone="0731-4014703",
        hours="Mon-Sat 9:00 AM - 5:00 PM",
        latitude=22.6538,
        longitude=75.8265,
    ),
]


@router.get("/locations", response_model=list[CampusLocationResponse])
def list_help_desk_locations(db: Session = Depends(get_db)) -> list[CampusLocationResponse]:
    """Return campus help desk coordinates and phone numbers for the Leaflet map."""
    rows = db.query(CampusLocation).order_by(CampusLocation.id.asc()).all()
    if not rows:
        return DEFAULT_HELP_DESKS
    return [CampusLocationResponse.model_validate(r) for r in rows]
