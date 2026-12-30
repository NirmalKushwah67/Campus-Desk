from datetime import datetime, timezone
from enum import Enum

from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


class AdmissionStatus(str, Enum):
    """Lifecycle states for an online admission application."""

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class AdmissionApplication(Base):
    """Online admission application with a private uploaded document."""

    __tablename__ = "admission_applications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    tracking_code: Mapped[str] = mapped_column(String(20), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    phone: Mapped[str] = mapped_column(String(30), nullable=False)
    course_id: Mapped[int | None] = mapped_column(
        ForeignKey("courses.id", ondelete="SET NULL"),
        nullable=True,
    )
    statement: Mapped[str | None] = mapped_column(String(1000), nullable=True)

    # Private document metadata (stored outside static directory)
    document_original_name: Mapped[str] = mapped_column(String(255), nullable=False)
    document_stored_name: Mapped[str] = mapped_column(String(255), nullable=False)
    document_content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    document_size: Mapped[int] = mapped_column(Integer, nullable=False)

    status: Mapped[str] = mapped_column(
        String(20),
        default=AdmissionStatus.PENDING.value,
        nullable=False,
    )
    admin_remarks: Mapped[str | None] = mapped_column(String(500), nullable=True)
    reviewed_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    course: Mapped["Course | None"] = relationship()
    reviewer: Mapped["User | None"] = relationship()
