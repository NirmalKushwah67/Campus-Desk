from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core.security import require_roles
from app.db.database import get_db
from app.models.services import MeetingBooking, MeetingStatus
from app.models.user import User, UserRole
from app.schemas.services import MeetingResponse, MeetingStatusUpdate

router = APIRouter(
    prefix="/teacher",
    tags=["Teacher"],
    dependencies=[Depends(require_roles(UserRole.TEACHER))],
)


@router.get("/meetings", response_model=list[MeetingResponse])
def list_teacher_meetings(
    current_teacher: User = Depends(require_roles(UserRole.TEACHER)),
    db: Session = Depends(get_db),
) -> list[MeetingResponse]:
    """List meetings booked with the currently logged-in teacher."""
    rows = (
        db.query(MeetingBooking)
        .options(joinedload(MeetingBooking.student), joinedload(MeetingBooking.teacher))
        .filter(MeetingBooking.teacher_id == current_teacher.id)
        .order_by(MeetingBooking.slot_time.asc())
        .all()
    )
    return [
        MeetingResponse(
            id=r.id,
            student_id=r.student_id,
            student_name=r.student.full_name if r.student else None,
            teacher_id=r.teacher_id,
            teacher_name=r.teacher.full_name if r.teacher else None,
            slot_time=r.slot_time,
            topic=r.topic,
            status=r.status,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.patch("/meetings/{meeting_id}", response_model=MeetingResponse)
def update_teacher_meeting_status(
    meeting_id: int,
    payload: MeetingStatusUpdate,
    current_teacher: User = Depends(require_roles(UserRole.TEACHER)),
    db: Session = Depends(get_db),
) -> MeetingResponse:
    """Allow a teacher to update the status of their own meeting."""
    booking = (
        db.query(MeetingBooking)
        .options(joinedload(MeetingBooking.student), joinedload(MeetingBooking.teacher))
        .filter(
            MeetingBooking.id == meeting_id,
            MeetingBooking.teacher_id == current_teacher.id,
        )
        .first()
    )
    if booking is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Meeting not found")

    if booking.status == MeetingStatus.CANCELLED.value and payload.status != MeetingStatus.CANCELLED.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cancelled meetings cannot be reactivated",
        )

    booking.status = payload.status
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This time slot is already booked",
        ) from exc
    db.refresh(booking)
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
