from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field

from app.models.admission import AdmissionStatus


class AdmissionSubmitResponse(BaseModel):
    """Response returned to an applicant after submitting an application."""

    id: int
    tracking_code: str
    full_name: str
    email: EmailStr
    course_id: int | None = None
    course_title: str | None = None
    status: AdmissionStatus
    created_at: datetime


class AdmissionStatusResponse(BaseModel):
    """Public status response (does not expose private document paths)."""

    tracking_code: str
    full_name: str
    course_title: str | None = None
    status: AdmissionStatus
    admin_remarks: str | None = None
    created_at: datetime
    reviewed_at: datetime | None = None


class AdmissionAdminResponse(BaseModel):
    """Full application details visible to admins."""

    id: int
    tracking_code: str
    full_name: str
    email: EmailStr
    phone: str
    course_id: int | None = None
    course_title: str | None = None
    statement: str | None = None
    document_original_name: str
    document_content_type: str
    document_size: int
    status: AdmissionStatus
    admin_remarks: str | None = None
    created_at: datetime
    reviewed_at: datetime | None = None


class AdmissionReviewRequest(BaseModel):
    """Admin decision payload for approving or rejecting an application."""

    status: Literal["approved", "rejected"]
    admin_remarks: str | None = Field(default=None, max_length=500)
