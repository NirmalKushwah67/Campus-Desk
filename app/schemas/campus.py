from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class NoticeCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=150)
    content: str = Field(..., min_length=2, max_length=1000)
    target_role: Literal["all", "visitor", "student", "teacher"] = "all"


class NoticeUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=150)
    content: str | None = Field(default=None, min_length=2, max_length=1000)
    target_role: Literal["all", "visitor", "student", "teacher"] | None = None


class NoticeResponse(BaseModel):
    id: int
    title: str
    content: str
    target_role: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class EventCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=150)
    kind: Literal["event", "activity"] = "event"
    description: str | None = Field(default=None, max_length=1000)
    location: str | None = Field(default=None, max_length=150)
    event_date: datetime
    max_participants: int | None = Field(default=None, ge=1)


class EventUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=150)
    kind: Literal["event", "activity"] | None = None
    description: str | None = Field(default=None, max_length=1000)
    location: str | None = Field(default=None, max_length=150)
    event_date: datetime | None = None
    max_participants: int | None = Field(default=None, ge=1)


class EventResponse(BaseModel):
    id: int
    title: str
    kind: str
    description: str | None = None
    location: str | None = None
    event_date: datetime
    max_participants: int | None = None
    registration_count: int = 0
    is_registered: bool = False
    created_at: datetime


class EventRegistrationResponse(BaseModel):
    id: int
    event_id: int
    student_id: int
    registered_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CampusLocationCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    building: str = Field(..., min_length=2, max_length=120)
    phone: str = Field(..., min_length=3, max_length=40)
    hours: str = Field(default="Mon-Fri 9:00 AM - 5:00 PM", max_length=100)
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)


class CampusLocationUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    building: str | None = Field(default=None, min_length=2, max_length=120)
    phone: str | None = Field(default=None, min_length=3, max_length=40)
    hours: str | None = Field(default=None, max_length=100)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)


class CampusLocationResponse(BaseModel):
    id: int
    name: str
    building: str
    phone: str
    hours: str
    latitude: float
    longitude: float

    model_config = ConfigDict(from_attributes=True)
