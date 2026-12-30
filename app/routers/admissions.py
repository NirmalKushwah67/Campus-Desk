import secrets
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from pydantic import EmailStr
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.db.database import get_db
from app.models.academic import Course
from app.models.admission import AdmissionApplication
from app.schemas.admission import AdmissionStatusResponse, AdmissionSubmitResponse

router = APIRouter(prefix="/admissions", tags=["Admissions"])

ALLOWED_EXTENSIONS: dict[str, set[str]] = {
    ".pdf": {"application/pdf"},
    ".jpg": {"image/jpeg"},
    ".jpeg": {"image/jpeg"},
    ".png": {"image/png"},
    ".webp": {"image/webp"},
}


def _matches_magic_bytes(ext: str, content: bytes) -> bool:
    """Verify file header magic bytes match the claimed extension."""
    if ext == ".pdf":
        return content.startswith(b"%PDF-")
    if ext in {".jpg", ".jpeg"}:
        return content.startswith(b"\xff\xd8\xff")
    if ext == ".png":
        return content.startswith(b"\x89PNG\r\n\x1a\n")
    if ext == ".webp":
        return len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP"
    return False


@router.post("/apply", response_model=AdmissionSubmitResponse, status_code=status.HTTP_201_CREATED)
async def submit_admission(
    full_name: str = Form(..., min_length=2, max_length=120),
    email: EmailStr = Form(...),
    phone: str = Form(..., min_length=5, max_length=30),
    course_id: int | None = Form(default=None),
    statement: str | None = Form(default=None, max_length=1000),
    document: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> AdmissionSubmitResponse:
    """Submit an online admission application with a private PDF or image document."""
    settings = get_settings()

    if course_id is not None and db.get(Course, course_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Selected course not found")

    original_name = Path(document.filename or "").name
    ext = Path(original_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS or document.content_type not in ALLOWED_EXTENSIONS[ext]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF, JPG, PNG, or WEBP files are allowed",
        )

    # Read up to max_upload_size_bytes + 1 to enforce size limit without loading huge files
    content = await document.read(settings.max_upload_size_bytes + 1)
    if len(content) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded document is empty",
        )
    if len(content) > settings.max_upload_size_bytes:
        max_mb = settings.max_upload_size_bytes / (1024 * 1024)
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"Document exceeds maximum size limit of {max_mb:.1f} MB",
        )

    if not _matches_magic_bytes(ext, content):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File content does not match a valid PDF or image",
        )

    # Store privately outside static directory with a random UUID filename
    admissions_dir = Path(settings.upload_dir) / "admissions"
    admissions_dir.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid4().hex}{ext}"
    (admissions_dir / stored_name).write_bytes(content)

    tracking_code = f"ADM-{secrets.token_hex(4).upper()}"
    application = AdmissionApplication(
        tracking_code=tracking_code,
        full_name=full_name.strip(),
        email=email.strip().lower(),
        phone=phone.strip(),
        course_id=course_id,
        statement=statement.strip() if statement else None,
        document_original_name=original_name or f"document{ext}",
        document_stored_name=stored_name,
        document_content_type=document.content_type or "application/octet-stream",
        document_size=len(content),
    )
    db.add(application)
    db.commit()

    saved = (
        db.query(AdmissionApplication)
        .options(joinedload(AdmissionApplication.course))
        .filter(AdmissionApplication.id == application.id)
        .first()
    )
    return AdmissionSubmitResponse(
        id=saved.id,
        tracking_code=saved.tracking_code,
        full_name=saved.full_name,
        email=saved.email,
        course_id=saved.course_id,
        course_title=saved.course.title if saved.course else None,
        status=saved.status,
        created_at=saved.created_at,
    )


@router.get("/status", response_model=AdmissionStatusResponse)
def check_admission_status(
    tracking_code: str = Query(..., min_length=4),
    email: str = Query(...),
    db: Session = Depends(get_db),
) -> AdmissionStatusResponse:
    """Allow an applicant to check their admission status using tracking code and email."""
    app_row = (
        db.query(AdmissionApplication)
        .options(joinedload(AdmissionApplication.course))
        .filter(
            AdmissionApplication.tracking_code == tracking_code.strip().upper(),
            AdmissionApplication.email == email.strip().lower(),
        )
        .first()
    )
    if app_row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No admission application found for that tracking code and email",
        )

    return AdmissionStatusResponse(
        tracking_code=app_row.tracking_code,
        full_name=app_row.full_name,
        course_title=app_row.course.title if app_row.course else None,
        status=app_row.status,
        admin_remarks=app_row.admin_remarks,
        created_at=app_row.created_at,
        reviewed_at=app_row.reviewed_at,
    )
