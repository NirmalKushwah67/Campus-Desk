from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.db.database import Base
from app.db.migrate import run_safe_migration
from app.models.admission import AdmissionApplication
from app.models.user import User, UserRole


def _make_legacy_db():
    """Create an isolated SQLite DB without the partial unique indexes (simulating an existing DB)."""
    eng = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=eng)
    with eng.begin() as conn:
        conn.execute(text("DROP INDEX IF EXISTS uq_active_teacher_slot"))
        conn.execute(text("DROP INDEX IF EXISTS uq_active_student_slot"))
    return eng


def test_migration_reports_duplicates_without_modifying_data():
    eng = _make_legacy_db()
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=eng)
    db = SessionLocal()
    try:
        t = User(full_name="Prof", email="p@c.edu", password_hash="x", role=UserRole.TEACHER.value)
        s1 = User(full_name="S1", email="s1@c.edu", password_hash="x", role=UserRole.STUDENT.value)
        s2 = User(full_name="S2", email="s2@c.edu", password_hash="x", role=UserRole.STUDENT.value)
        db.add_all([t, s1, s2])
        db.commit()

        # Insert duplicate active bookings for the same teacher & slot
        with eng.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO meeting_bookings (student_id, teacher_id, slot_time, topic, status, created_at) "
                    "VALUES (:s1, :t, '2026-12-20 10:00:00', 'T1', 'booked', '2026-11-27 10:00:00'), "
                    "       (:s2, :t, '2026-12-20 10:00:00', 'T2', 'booked', '2026-11-27 10:01:00')"
                ),
                {"s1": s1.id, "s2": s2.id, "t": t.id},
            )
    finally:
        db.close()

    res = run_safe_migration(eng)
    assert res.ok is False
    assert res.indexes_created is False
    assert len(res.duplicate_teacher_slots) == 1
    assert res.duplicate_teacher_slots[0][2] == 2

    # Ensure no rows were deleted
    with eng.connect() as conn:
        count = conn.execute(text("SELECT COUNT(*) FROM meeting_bookings")).scalar()
        assert count == 2


def test_migration_creates_indexes_and_missing_demo_pdf(tmp_path, monkeypatch):
    eng = _make_legacy_db()
    monkeypatch.setattr(get_settings(), "upload_dir", str(tmp_path))

    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=eng)
    db = SessionLocal()
    try:
        db.add(
            AdmissionApplication(
                tracking_code="ADM-DEMO2026",
                full_name="Charlie Davis",
                email="charlie@example.com",
                phone="555-0188",
                document_original_name="transcript.pdf",
                document_stored_name="demo-placeholder.pdf",
                document_content_type="application/pdf",
                document_size=100,
                status="pending",
                created_at=datetime.now(timezone.utc),
            )
        )
        db.commit()
    finally:
        db.close()

    res = run_safe_migration(eng)
    assert res.ok is True
    assert res.indexes_created is True
    assert res.demo_pdf_created is True

    pdf_path = Path(tmp_path) / "admissions" / "demo-placeholder.pdf"
    assert pdf_path.is_file()
    assert pdf_path.read_bytes().startswith(b"%PDF-")

    with eng.connect() as conn:
        idx_names = {
            row[0]
            for row in conn.execute(
                text("SELECT name FROM sqlite_master WHERE type='index'")
            ).fetchall()
        }
        assert "uq_active_teacher_slot" in idx_names
        assert "uq_active_student_slot" in idx_names
