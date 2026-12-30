import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.models.academic import Course, Department, TeacherProfile
from app.models.admission import AdmissionApplication
from app.models.campus import CampusLocation, EventActivity, EventRegistration, Notice
from app.models.helpdesk import KBDocument, SupportTicket
from app.models.services import Complaint, FeeRecord, MeetingBooking
from app.models.user import User, UserRole


DEMO_PDF_BYTES = (
    b"%PDF-1.4\n"
    b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
    b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n"
    b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 144] "
    b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n"
    b"4 0 obj\n<< /Length 55 >>\nstream\n"
    b"BT /F1 12 Tf 20 80 Td (Demo Academic Transcript) Tj ET\n"
    b"endstream\nendobj\n"
    b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n"
    b"xref\n0 6\n"
    b"0000000000 65535 f \n"
    b"0000000009 00000 n \n"
    b"0000000058 00000 n \n"
    b"0000000115 00000 n \n"
    b"0000000241 00000 n \n"
    b"0000000346 00000 n \n"
    b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n416\n%%EOF\n"
)


def seed_demo_data(db: Session) -> None:
    """Populate made-up demo data if the database has no users yet."""
    if db.query(User).first() is not None:
        return

    # On Vercel, never create accounts with the passwords published in this repo
    demo_password = os.getenv("DEMO_PASSWORD")
    if os.getenv("VERCEL") and not demo_password:
        raise RuntimeError("Set the DEMO_PASSWORD environment variable before deploying")

    # 1. Users (admin, teachers, students)
    admin = User(
        full_name="Campus Admin",
        email="admin@campusdesk.edu",
        password_hash=hash_password(demo_password or "admin123"),
        role=UserRole.ADMIN.value,
    )
    grace = User(
        full_name="Dr. Grace Hopper",
        email="grace.hopper@campusdesk.edu",
        password_hash=hash_password(demo_password or "teacher123"),
        role=UserRole.TEACHER.value,
    )
    alan = User(
        full_name="Dr. Alan Turing",
        email="alan.turing@campusdesk.edu",
        password_hash=hash_password(demo_password or "teacher123"),
        role=UserRole.TEACHER.value,
    )
    alice = User(
        full_name="Alice Johnson",
        email="alice@campusdesk.edu",
        password_hash=hash_password(demo_password or "student123"),
        role=UserRole.STUDENT.value,
    )
    bob = User(
        full_name="Bob Smith",
        email="bob@campusdesk.edu",
        password_hash=hash_password(demo_password or "student123"),
        role=UserRole.STUDENT.value,
    )
    db.add_all([admin, grace, alan, alice, bob])
    db.flush()

    # 2. IPS Academy, Indore Institutes / Departments
    ies_dept = Department(name="Institute of Engineering & Science (IES)", code="IES")
    soc_dept = Department(name="School of Computers (SOC)", code="SOC")
    ibmr_dept = Department(name="Institute of Business Management & Research (IBMR)", code="IBMR")
    law_dept = Department(name="College of Law (COL)", code="COL")
    arch_dept = Department(name="School of Architecture (SOA)", code="SOA")
    isr_dept = Department(name="Institute of Science and Research (ISR)", code="ISR")
    com_dept = Department(name="College of Commerce (COC)", code="COC")
    pharm_dept = Department(name="College of Pharmacy (COP)", code="COP")
    db.add_all([ies_dept, soc_dept, ibmr_dept, law_dept, arch_dept, isr_dept, com_dept, pharm_dept])
    db.flush()

    # 3. Teacher Profiles (kept in DB for teacher portal & meetings)
    db.add_all(
        [
            TeacherProfile(
                user_id=grace.id,
                department_id=ies_dept.id,
                designation="Professor & HOD",
                qualification="Ph.D. in Computer Science & Engineering",
                office_room="IES Block - 101",
                bio="Specializes in software engineering, AI systems, and RGPV curriculum.",
            ),
            TeacherProfile(
                user_id=alan.id,
                department_id=soc_dept.id,
                designation="Associate Professor",
                qualification="Ph.D. in Computer Applications",
                office_room="SOC Block - 204",
                bio="Focuses on algorithms, machine learning, and MCA/BCA projects.",
            ),
        ]
    )

    # 4. IPS Academy, Indore Courses
    db.add_all(
        [
            Course(
                title="B.Tech Computer Science & Engineering",
                code="IES-CSE",
                description="4-year NBA-accredited undergraduate engineering degree (RGPV affiliated) covering software systems and networks.",
                semester=1,
                credits=4,
                department_id=ies_dept.id,
                teacher_id=grace.id,
            ),
            Course(
                title="B.Tech CSE (Artificial Intelligence & Machine Learning)",
                code="IES-AIML",
                description="4-year B.Tech specialization in AI, machine learning, deep learning, and data science.",
                semester=1,
                credits=4,
                department_id=ies_dept.id,
                teacher_id=alan.id,
            ),
            Course(
                title="B.Tech Civil Engineering",
                code="IES-CE",
                description="4-year undergraduate engineering program in structural, geotechnical, and transportation engineering.",
                semester=1,
                credits=4,
                department_id=ies_dept.id,
            ),
            Course(
                title="BCA (Bachelor of Computer Applications)",
                code="SOC-BCA",
                description="3-year undergraduate degree at School of Computers covering programming, databases, and web apps.",
                semester=1,
                credits=4,
                department_id=soc_dept.id,
                teacher_id=alan.id,
            ),
            Course(
                title="MCA (Master of Computer Applications)",
                code="SOC-MCA",
                description="2-year postgraduate degree in advanced software development, cloud computing, and enterprise systems.",
                semester=1,
                credits=4,
                department_id=soc_dept.id,
                teacher_id=grace.id,
            ),
            Course(
                title="Integrated MCA",
                code="SOC-IMCA",
                description="5-year integrated undergraduate + postgraduate computer applications program.",
                semester=1,
                credits=4,
                department_id=soc_dept.id,
            ),
            Course(
                title="MBA (Core / Finance / Marketing / IB)",
                code="IBMR-MBA",
                description="2-year UGC-autonomous postgraduate management program with corporate placement support.",
                semester=1,
                credits=4,
                department_id=ibmr_dept.id,
            ),
            Course(
                title="BBA (Bachelor of Business Administration)",
                code="IBMR-BBA",
                description="3-year undergraduate management program including BBA and BBA (Foreign Trade).",
                semester=1,
                credits=3,
                department_id=ibmr_dept.id,
            ),
            Course(
                title="LL.B. (Hons.)",
                code="COL-LLB",
                description="3-year BCI-approved law degree covering constitutional, corporate, and criminal law.",
                semester=1,
                credits=4,
                department_id=law_dept.id,
            ),
            Course(
                title="B.A. LL.B. (Hons.) / B.B.A. LL.B. (Hons.)",
                code="COL-BALLB",
                description="5-year integrated law degree approved by the Bar Council of India (BCI).",
                semester=1,
                credits=4,
                department_id=law_dept.id,
            ),
            Course(
                title="B.Arch (Bachelor of Architecture)",
                code="SOA-BARCH",
                description="5-year COA-approved professional architecture degree (est. 1994) in design and urban planning.",
                semester=1,
                credits=5,
                department_id=arch_dept.id,
            ),
            Course(
                title="B.Sc. (Computer Science / Biotechnology / PCM)",
                code="ISR-BSC",
                description="3-year undergraduate science program at the Institute of Science and Research.",
                semester=1,
                credits=3,
                department_id=isr_dept.id,
            ),
            Course(
                title="B.Com (Hons. / FinTech / Business Analytics)",
                code="COC-BCOM",
                description="3-year undergraduate commerce degree with tracks in US CMA, FinTech, and Business Analytics.",
                semester=1,
                credits=3,
                department_id=com_dept.id,
            ),
            Course(
                title="B.Pharm (Bachelor of Pharmacy)",
                code="COP-BPHARM",
                description="4-year undergraduate pharmacy degree at IPS Academy College of Pharmacy.",
                semester=1,
                credits=4,
                department_id=pharm_dept.id,
            ),
        ]
    )

    # 5. Notices
    db.add_all(
        [
            Notice(
                title="Fall 2026 Semester Orientation",
                content="Welcome to the college! Orientation begins Monday at 9:00 AM in the Main Auditorium.",
                target_role="all",
                created_by=admin.id,
            ),
            Notice(
                title="Midterm Exam Timetable Released",
                content="Midterm exams will take place from December 14 to December 18.",
                target_role="student",
                created_by=admin.id,
            ),
            Notice(
                title="Faculty Curriculum Review",
                content="Departmental curriculum review meeting is scheduled for Friday at 3:00 PM.",
                target_role="teacher",
                created_by=admin.id,
            ),
        ]
    )

    # 6. Events & Activities
    now = datetime.now(timezone.utc)
    hackathon = EventActivity(
        title="Annual Coding Hackathon",
        kind="activity",
        description="Build a campus utility in 24 hours with your team.",
        location="Innovation Lab",
        event_date=now + timedelta(days=7),
        max_participants=50,
        created_by=admin.id,
    )
    career_fair = EventActivity(
        title="Annual Career & Internship Fair",
        kind="event",
        description="Meet engineering recruiters and alumni mentors.",
        location="Main Auditorium",
        event_date=now + timedelta(days=14),
        max_participants=200,
        created_by=admin.id,
    )
    db.add_all([hackathon, career_fair])
    db.flush()
    db.add(EventRegistration(event_id=hackathon.id, student_id=alice.id))

    # 7. Fee Records (no real payments)
    db.add_all(
        [
            FeeRecord(
                student_id=alice.id,
                semester="Fall 2026",
                amount=1200.0,
                description="Tuition & Lab Fee",
                status="pending",
                due_date=date(2026, 12, 15),
            ),
            FeeRecord(
                student_id=alice.id,
                semester="Spring 2026",
                amount=1000.0,
                description="Tuition Fee",
                status="paid",
                paid_at=now - timedelta(days=60),
            ),
            FeeRecord(
                student_id=bob.id,
                semester="Fall 2026",
                amount=1200.0,
                description="Tuition & Lab Fee",
                status="pending",
                due_date=date(2026, 12, 15),
            ),
        ]
    )

    # 8. Teacher Meeting Booking (fixed 30-minute slot in the future)
    demo_slot = (now + timedelta(days=2)).replace(hour=10, minute=0, second=0, microsecond=0)
    db.add(
        MeetingBooking(
            student_id=alice.id,
            teacher_id=grace.id,
            slot_time=demo_slot,
            topic="Major project architecture review",
            status="booked",
        )
    )

    # 9. Student Complaint
    db.add(
        Complaint(
            student_id=alice.id,
            subject="Lab 3 Projector Issue",
            message="The projector in Computer Lab 3 flickers during lectures.",
            status="open",
        )
    )

    # 10. Sample Pending Admission (with actual private PDF file on disk)
    admissions_dir = Path(get_settings().upload_dir) / "admissions"
    admissions_dir.mkdir(parents=True, exist_ok=True)
    demo_doc_name = "demo-placeholder.pdf"
    (admissions_dir / demo_doc_name).write_bytes(DEMO_PDF_BYTES)

    db.add(
        AdmissionApplication(
            tracking_code="ADM-DEMO2026",
            full_name="Charlie Davis",
            email="charlie@example.com",
            phone="+1-555-0188",
            statement="Passionate about building software and AI systems.",
            document_original_name="transcript.pdf",
            document_stored_name=demo_doc_name,
            document_content_type="application/pdf",
            document_size=len(DEMO_PDF_BYTES),
            status="pending",
        )
    )

    # 11. Knowledge Base Documents & Sample Ticket (IPS Academy, Indore)
    db.add_all(
        [
            KBDocument(
                title="IPS Academy Indore Overview & Accreditation",
                content="IPS Academy Indore is one of Indore's premier colleges, spread across a 58-acre campus at Knowledge Village, Rajendra Nagar, A.B. Road, Indore - 452012, Madhya Pradesh.",
                category="general",
                is_public=True,
            ),
            KBDocument(
                title="Library Timings",
                content="The Central Library at IPS Academy Indore is open Monday to Saturday from 8:00 AM to 8:00 PM.",
                category="general",
                is_public=True,
            ),
            KBDocument(
                title="Online Admission Requirements",
                content="Applicants can apply online via the Admission form with a PDF or image transcript under 2 MB, or call 0731-2539131 / 0731-4014601.",
                category="admissions",
                is_public=True,
            ),
            KBDocument(
                title="Fee Payment Policy",
                content="Fall 2026 tuition fees are due by December 15, 2026. Contact the IPS Academy Accounts Desk at 0731-4014602 for assistance.",
                category="fees",
                is_public=True,
            ),
        ]
    )
    db.add(
        SupportTicket(
            visitor_email="prospective@example.com",
            subject="Hostel Availability",
            message="Are on-campus hostel rooms available for first-year students?",
            status="open",
        )
    )

    # 12. Campus Map Help Desks (IPS Academy, Indore)
    db.add_all(
        [
            CampusLocation(
                name="IPS Academy - Main & IES Admission Help Desk",
                building="Knowledge Village, Rajendra Nagar, A.B. Road, Indore - 452012",
                phone="0731-4014601",
                hours="Mon-Sat 9:00 AM - 5:00 PM",
                latitude=22.6547,
                longitude=75.8260,
            ),
            CampusLocation(
                name="IPS Academy - School of Computers (SOC) Help Desk",
                building="SOC Block, Rajendra Nagar, Indore",
                phone="0731-4014563",
                hours="Mon-Sat 9:00 AM - 5:00 PM",
                latitude=22.6552,
                longitude=75.8268,
            ),
            CampusLocation(
                name="IPS Academy - College of Commerce Help Desk",
                building="Commerce Wing, Rajendra Nagar, Indore",
                phone="0731-4014515",
                hours="Mon-Sat 9:00 AM - 4:30 PM",
                latitude=22.6542,
                longitude=75.8253,
            ),
            CampusLocation(
                name="IPS Academy - College of Pharmacy Help Desk",
                building="Pharmacy Block, Rajendra Nagar, Indore",
                phone="0731-4014703",
                hours="Mon-Sat 9:00 AM - 5:00 PM",
                latitude=22.6538,
                longitude=75.8265,
            ),
        ]
    )

    db.commit()
