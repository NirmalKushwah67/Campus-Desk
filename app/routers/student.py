from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core.security import require_roles
from app.db.database import get_db
from app.models.campus import EventActivity, EventRegistration
from app.models.services import Complaint, FeeRecord, MeetingBooking, MeetingStatus
from app.models.user import User, UserRole
from app.routers.public import serialize_event
from app.schemas.campus import EventRegistrationResponse, EventResponse
from app.schemas.services import (
    ComplaintCreate,
    ComplaintResponse,
    FeeResponse,
    MeetingCreate,
    MeetingResponse,
)

router = APIRouter(
    prefix="/student",
    tags=["Student"],
    dependencies=[Depends(require_roles(UserRole.STUDENT))],
)


def _serialize_fee(fee: FeeRecord) -> FeeResponse:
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


def _serialize_meeting(booking: MeetingBooking) -> MeetingResponse:
    return MeetingResponse(
        id=booking.id,
        student_id=booking.student_id,
        student_name=booking.student.full_name if booking.student else None,
        teacher_id=booking.teacher_id,
        teacher_name=booking.teacher.full_name if booking.teacher else None,
        slot_time=booking.slot_time,
        topic=booking.topic,
        status=booking.status,
        created_at=booking.created_at,
    )


def _serialize_complaint(complaint: Complaint) -> ComplaintResponse:
    return ComplaintResponse(
        id=complaint.id,
        student_id=complaint.student_id,
        student_name=complaint.student.full_name if complaint.student else None,
        subject=complaint.subject,
        message=complaint.message,
        status=complaint.status,
        admin_reply=complaint.admin_reply,
        created_at=complaint.created_at,
        resolved_at=complaint.resolved_at,
    )


@router.post(
    "/events/{event_id}/signup",
    response_model=EventRegistrationResponse,
    status_code=status.HTTP_201_CREATED,
)
def signup_for_event(
    event_id: int,
    current_student: User = Depends(require_roles(UserRole.STUDENT)),
    db: Session = Depends(get_db),
) -> EventRegistration:
    """Sign up the logged-in student for an event or activity (once only)."""
    event = db.get(EventActivity, event_id)
    if event is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Event or activity not found",
        )

    event_dt = (
        event.event_date.replace(tzinfo=timezone.utc)
        if event.event_date.tzinfo is None
        else event.event_date.astimezone(timezone.utc)
    )
    if event_dt <= datetime.now(timezone.utc):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot sign up for past events",
        )

    existing = (
        db.query(EventRegistration)
        .filter(
            EventRegistration.event_id == event_id,
            EventRegistration.student_id == current_student.id,
        )
        .first()
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You have already signed up for this event or activity",
        )

    if event.max_participants is not None:
        current_count = (
            db.query(EventRegistration)
            .filter(EventRegistration.event_id == event_id)
            .count()
        )
        if current_count >= event.max_participants:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This event or activity is full",
            )

    registration = EventRegistration(event_id=event_id, student_id=current_student.id)
    db.add(registration)
    db.commit()
    db.refresh(registration)
    return registration


@router.get("/events", response_model=list[EventResponse])
def list_my_events(
    current_student: User = Depends(require_roles(UserRole.STUDENT)),
    db: Session = Depends(get_db),
) -> list[EventResponse]:
    """List events and activities the current student has signed up for."""
    events = (
        db.query(EventActivity)
        .join(EventRegistration, EventRegistration.event_id == EventActivity.id)
        .options(joinedload(EventActivity.registrations))
        .filter(EventRegistration.student_id == current_student.id)
        .order_by(EventActivity.event_date.asc())
        .all()
    )
    return [serialize_event(ev, current_student.id) for ev in events]


# --- Fee Records (own data only) ---


@router.get("/fees", response_model=list[FeeResponse])
def list_my_fees(
    current_student: User = Depends(require_roles(UserRole.STUDENT)),
    db: Session = Depends(get_db),
) -> list[FeeResponse]:
    """Return only the logged-in student's fee records."""
    rows = (
        db.query(FeeRecord)
        .options(joinedload(FeeRecord.student))
        .filter(FeeRecord.student_id == current_student.id)
        .order_by(FeeRecord.created_at.desc())
        .all()
    )
    return [_serialize_fee(r) for r in rows]


# --- Teacher Meeting Bookings (own data only, no double booking) ---


@router.get("/meetings", response_model=list[MeetingResponse])
def list_my_meetings(
    current_student: User = Depends(require_roles(UserRole.STUDENT)),
    db: Session = Depends(get_db),
) -> list[MeetingResponse]:
    """Return only the logged-in student's meeting bookings."""
    rows = (
        db.query(MeetingBooking)
        .options(joinedload(MeetingBooking.student), joinedload(MeetingBooking.teacher))
        .filter(MeetingBooking.student_id == current_student.id)
        .order_by(MeetingBooking.slot_time.asc())
        .all()
    )
    return [_serialize_meeting(r) for r in rows]


@router.post("/meetings", response_model=MeetingResponse, status_code=status.HTTP_201_CREATED)
def book_teacher_meeting(
    payload: MeetingCreate,
    current_student: User = Depends(require_roles(UserRole.STUDENT)),
    db: Session = Depends(get_db),
) -> MeetingResponse:
    """Book a meeting with a teacher while preventing double booking."""
    teacher = db.get(User, payload.teacher_id)
    if teacher is None or teacher.role != UserRole.TEACHER.value:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Teacher not found")

    # Prevent double booking for the teacher at the same slot_time
    teacher_conflict = (
        db.query(MeetingBooking)
        .filter(
            MeetingBooking.teacher_id == payload.teacher_id,
            MeetingBooking.slot_time == payload.slot_time,
            MeetingBooking.status == MeetingStatus.BOOKED.value,
        )
        .first()
    )
    if teacher_conflict is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This teacher time slot is already booked",
        )

    # Prevent the student from double booking themselves at the same slot_time
    student_conflict = (
        db.query(MeetingBooking)
        .filter(
            MeetingBooking.student_id == current_student.id,
            MeetingBooking.slot_time == payload.slot_time,
            MeetingBooking.status == MeetingStatus.BOOKED.value,
        )
        .first()
    )
    if student_conflict is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You already have a meeting booked at this time",
        )

    booking = MeetingBooking(
        student_id=current_student.id,
        teacher_id=payload.teacher_id,
        slot_time=payload.slot_time,
        topic=payload.topic.strip(),
    )
    db.add(booking)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This time slot is already booked",
        ) from exc

    saved = (
        db.query(MeetingBooking)
        .options(joinedload(MeetingBooking.student), joinedload(MeetingBooking.teacher))
        .filter(MeetingBooking.id == booking.id)
        .first()
    )
    return _serialize_meeting(saved)


@router.patch("/meetings/{meeting_id}/cancel", response_model=MeetingResponse)
def cancel_my_meeting(
    meeting_id: int,
    current_student: User = Depends(require_roles(UserRole.STUDENT)),
    db: Session = Depends(get_db),
) -> MeetingResponse:
    """Cancel a meeting belonging to the logged-in student."""
    booking = (
        db.query(MeetingBooking)
        .options(joinedload(MeetingBooking.student), joinedload(MeetingBooking.teacher))
        .filter(
            MeetingBooking.id == meeting_id,
            MeetingBooking.student_id == current_student.id,
        )
        .first()
    )
    if booking is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Meeting not found")

    booking.status = MeetingStatus.CANCELLED.value
    db.commit()
    db.refresh(booking)
    return _serialize_meeting(booking)


# --- Complaints (own data only) ---


@router.get("/complaints", response_model=list[ComplaintResponse])
def list_my_complaints(
    current_student: User = Depends(require_roles(UserRole.STUDENT)),
    db: Session = Depends(get_db),
) -> list[ComplaintResponse]:
    """Return only the logged-in student's complaints."""
    rows = (
        db.query(Complaint)
        .options(joinedload(Complaint.student))
        .filter(Complaint.student_id == current_student.id)
        .order_by(Complaint.created_at.desc())
        .all()
    )
    return [_serialize_complaint(r) for r in rows]


@router.post("/complaints", response_model=ComplaintResponse, status_code=status.HTTP_201_CREATED)
def submit_complaint(
    payload: ComplaintCreate,
    current_student: User = Depends(require_roles(UserRole.STUDENT)),
    db: Session = Depends(get_db),
) -> ComplaintResponse:
    """Submit a new complaint for the logged-in student."""
    complaint = Complaint(
        student_id=current_student.id,
        subject=payload.subject.strip(),
        message=payload.message.strip(),
    )
    db.add(complaint)
    db.commit()

    saved = (
        db.query(Complaint)
        .options(joinedload(Complaint.student))
        .filter(Complaint.id == complaint.id)
        .first()
    )
    return _serialize_complaint(saved)
