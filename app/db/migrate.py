from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.db.database import engine as default_engine
from app.db.init_db import DEMO_PDF_BYTES
from app.models.admission import AdmissionApplication


@dataclass
class MigrationResult:
    """Outcome of running the safe database migration."""

    ok: bool
    duplicate_teacher_slots: list[tuple[int, str, int]]
    duplicate_student_slots: list[tuple[int, str, int]]
    indexes_created: bool
    demo_pdf_created: bool
    message: str


def run_safe_migration(target_engine: Engine | None = None) -> MigrationResult:
    """
    Safely migrate an existing database without deleting any data:
    1. Detect and report any duplicate active ('booked') teacher or student slots.
       If duplicates exist, stop and ask before changing anything.
    2. Create partial unique indexes uq_active_teacher_slot and uq_active_student_slot.
    3. Create the missing demo-placeholder.pdf file if its admission record exists.
    """
    eng = target_engine or default_engine
    SessionFactory = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    with eng.connect() as conn:
        dup_teacher_rows = conn.execute(
            text(
                "SELECT teacher_id, slot_time, COUNT(*) AS cnt "
                "FROM meeting_bookings "
                "WHERE status = 'booked' "
                "GROUP BY teacher_id, slot_time "
                "HAVING COUNT(*) > 1"
            )
        ).fetchall()
        dup_student_rows = conn.execute(
            text(
                "SELECT student_id, slot_time, COUNT(*) AS cnt "
                "FROM meeting_bookings "
                "WHERE status = 'booked' "
                "GROUP BY student_id, slot_time "
                "HAVING COUNT(*) > 1"
            )
        ).fetchall()

    dup_teachers = [(int(r[0]), str(r[1]), int(r[2])) for r in dup_teacher_rows]
    dup_students = [(int(r[0]), str(r[1]), int(r[2])) for r in dup_student_rows]

    if dup_teachers or dup_students:
        return MigrationResult(
            ok=False,
            duplicate_teacher_slots=dup_teachers,
            duplicate_student_slots=dup_students,
            indexes_created=False,
            demo_pdf_created=False,
            message=(
                "Duplicate active bookings found. No data was changed and indexes were not created. "
                "Please review the duplicates and confirm how you want to resolve them."
            ),
        )

    with eng.begin() as conn:
        conn.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_active_teacher_slot "
                "ON meeting_bookings (teacher_id, slot_time) "
                "WHERE status = 'booked'"
            )
        )
        conn.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_active_student_slot "
                "ON meeting_bookings (student_id, slot_time) "
                "WHERE status = 'booked'"
            )
        )

    demo_pdf_created = False
    db: Session = SessionFactory()
    try:
        demo_app = (
            db.query(AdmissionApplication)
            .filter(AdmissionApplication.document_stored_name == "demo-placeholder.pdf")
            .first()
        )
        if demo_app is not None:
            admissions_dir = Path(get_settings().upload_dir) / "admissions"
            admissions_dir.mkdir(parents=True, exist_ok=True)
            pdf_path = admissions_dir / "demo-placeholder.pdf"
            if not pdf_path.is_file():
                pdf_path.write_bytes(DEMO_PDF_BYTES)
                demo_pdf_created = True
    finally:
        db.close()

    return MigrationResult(
        ok=True,
        duplicate_teacher_slots=[],
        duplicate_student_slots=[],
        indexes_created=True,
        demo_pdf_created=demo_pdf_created,
        message="Migration completed safely without deleting any data.",
    )


if __name__ == "__main__":
    result = run_safe_migration()
    print(result.message)
    if result.duplicate_teacher_slots:
        print("Duplicate teacher slots (teacher_id, slot_time, count):", result.duplicate_teacher_slots)
    if result.duplicate_student_slots:
        print("Duplicate student slots (student_id, slot_time, count):", result.duplicate_student_slots)
    print(f"Indexes created: {result.indexes_created} | Demo PDF created: {result.demo_pdf_created}")
