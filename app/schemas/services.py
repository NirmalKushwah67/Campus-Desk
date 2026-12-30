from datetime import date, datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class FeeCreate(BaseModel):
    student_id: int
    semester: str = Field(..., min_length=2, max_length=50)
    amount: float = Field(..., gt=0)
    description: str | None = Field(default=None, max_length=255)
    due_date: date | None = None
    status: Literal["pending", "paid"] = "pending"


class FeeUpdate(BaseModel):
    semester: str | None = Field(default=None, min_length=2, max_length=50)
    amount: float | None = Field(default=None, gt=0)
    description: str | None = Field(default=None, max_length=255)
    due_date: date | None = None
    status: Literal["pending", "paid"] | None = None


class FeeResponse(BaseModel):
    id: int
    student_id: int
    student_name: str | None = None
    semester: str
    amount: float
    description: str | None = None
    status: str
    due_date: date | None = None
    paid_at: datetime | None = None
    created_at: datetime


class MeetingCreate(BaseModel):
    teacher_id: int
    slot_time: datetime
    topic: str = Field(..., min_length=2, max_length=255)

    @field_validator("slot_time")
    @classmethod
    def validate_slot_time(cls, value: datetime) -> datetime:
        dt = value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
        if dt.minute not in (0, 30) or dt.second != 0 or dt.microsecond != 0:
            raise ValueError("Meeting slots must be on fixed 30-minute boundaries (:00 or :30)")
        if dt <= datetime.now(timezone.utc):
            raise ValueError("Meeting slot must be in the future")
        return dt


class MeetingStatusUpdate(BaseModel):
    status: Literal["booked", "completed", "cancelled"]


class MeetingResponse(BaseModel):
    id: int
    student_id: int
    student_name: str | None = None
    teacher_id: int
    teacher_name: str | None = None
    slot_time: datetime
    topic: str
    status: str
    created_at: datetime


class ComplaintCreate(BaseModel):
    subject: str = Field(..., min_length=2, max_length=150)
    message: str = Field(..., min_length=5, max_length=1000)


class ComplaintReplyUpdate(BaseModel):
    status: Literal["open", "in_progress", "resolved"]
    admin_reply: str | None = Field(default=None, max_length=500)


class ComplaintResponse(BaseModel):
    id: int
    student_id: int
    student_name: str | None = None
    subject: str
    message: str
    status: str
    admin_reply: str | None = None
    created_at: datetime
    resolved_at: datetime | None = None
