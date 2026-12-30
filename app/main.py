import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, status
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings
from app.db.database import Base, SessionLocal, check_db_connection, engine
from app.db.init_db import seed_demo_data
from app.models import academic as _academic_models  # noqa: F401
from app.models import admission as _admission_models  # noqa: F401
from app.models import campus as _campus_models  # noqa: F401
from app.models import helpdesk as _helpdesk_models  # noqa: F401
from app.models import services as _services_models  # noqa: F401
from app.models import user as _user_models  # noqa: F401
from app.routers import admin, admissions, auth, helpdesk, public, student, teacher

logger = logging.getLogger(__name__)
settings = get_settings()
STATIC_DIR = Path(__file__).resolve().parent / "static"


def init_database() -> None:
    """Create database tables and seed demo data; raise on database startup errors."""
    try:
        Base.metadata.create_all(bind=engine)
        db = SessionLocal()
        try:
            seed_demo_data(db)
        finally:
            db.close()
    except SQLAlchemyError as exc:
        logger.error("Database startup failed: %s", exc)
        raise


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Initialize database on startup without hiding connection errors."""
    init_database()
    yield


app = FastAPI(
    title=settings.app_name,
    description="College Management System with AI Help Desk",
    version="0.2.0",
    lifespan=lifespan,
)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

app.include_router(auth.router)
app.include_router(public.router)
app.include_router(admissions.router)
app.include_router(student.router)
app.include_router(teacher.router)
app.include_router(helpdesk.router)
app.include_router(admin.router)


@app.get("/", include_in_schema=False)
def home_page() -> FileResponse:
    """Serve the public CampusDesk home page (courses & teachers directory)."""
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/login", include_in_schema=False)
def login_page() -> FileResponse:
    """Serve the simple login and student registration page."""
    return FileResponse(STATIC_DIR / "login.html")


@app.get("/admin", include_in_schema=False)
def admin_page() -> FileResponse:
    """Serve the admin management page for courses, teachers, and departments."""
    return FileResponse(STATIC_DIR / "admin.html")


@app.get("/admission", include_in_schema=False)
def admission_page() -> FileResponse:
    """Serve the online admission form and status checker page."""
    return FileResponse(STATIC_DIR / "admission.html")


@app.get("/events", include_in_schema=False)
def events_page() -> FileResponse:
    """Serve the events, activities, and notices page."""
    return FileResponse(STATIC_DIR / "events.html")


@app.get("/student", include_in_schema=False)
def student_page() -> FileResponse:
    """Serve the student portal (fees, teacher meetings, complaints)."""
    return FileResponse(STATIC_DIR / "student.html")


@app.get("/teacher", include_in_schema=False)
def teacher_page() -> FileResponse:
    """Serve the teacher portal (booked student meetings)."""
    return FileResponse(STATIC_DIR / "teacher.html")


@app.get("/helpdesk", include_in_schema=False)
def helpdesk_page() -> FileResponse:
    """Serve the AI Help Desk chat and support ticket page."""
    return FileResponse(STATIC_DIR / "helpdesk.html")


@app.get("/map", include_in_schema=False)
def campus_map_page() -> FileResponse:
    """Serve the interactive Leaflet + OpenStreetMap campus help desk map."""
    return FileResponse(STATIC_DIR / "map.html")


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> FileResponse:
    """Serve the Campus Desk favicon to avoid 404 requests in browsers."""
    return FileResponse(STATIC_DIR / "favicon.ico", media_type="image/x-icon")


@app.get("/health")
def health() -> dict[str, str]:
    """Basic health check route."""
    return {"status": "ok", "app": settings.app_name}


@app.get("/health/db")
def health_db() -> dict[str, str]:
    """Test route to verify PostgreSQL database connectivity."""
    try:
        check_db_connection()
        return {"status": "ok", "database": "connected"}
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Database connection failed: {exc}",
        ) from exc
