import logging
import re

import httpx
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.models.academic import Course, TeacherProfile
from app.models.admission import AdmissionApplication
from app.models.campus import CampusLocation, EventActivity, EventRegistration, Notice
from app.models.helpdesk import ChatLog, KBDocument, SupportTicket
from app.models.services import Complaint, FeeRecord, MeetingBooking
from app.models.user import User, UserRole
from app.routers.public import DEFAULT_HELP_DESKS
from app.schemas.helpdesk import ChatTurn

logger = logging.getLogger(__name__)

STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "for",
    "from", "how", "i", "in", "is", "it", "me", "my", "of", "on", "or",
    "our", "tell", "the", "to", "what", "when", "where", "which", "who",
    "will", "with", "you", "your", "about", "please", "show", "get",
}


COURSE_INTENT_WORDS = {
    "course", "courses", "program", "programs", "degree", "degrees",
    "btech", "bca", "mca", "bba", "mba", "llb", "law", "civil", "arch",
    "barch", "syllabus", "credit", "credits", "semester", "study", "offered", "offer",
}
TEACHER_INTENT_WORDS = {
    "teacher", "teachers", "faculty", "professor", "professors",
    "mentor", "instructor", "office", "cabin",
}
NOTICE_INTENT_WORDS = {
    "notice", "notices", "announcement", "announcements",
    "exam", "exams", "timetable", "schedule", "holiday", "orientation",
}
EVENT_INTENT_WORDS = {
    "event", "events", "activity", "activities",
    "hackathon", "fair", "fest", "workshop", "competition",
}
STUDENT_SUMMARY_WORDS = {
    "everything", "summary", "overview", "status", "record", "records", "profile", "pending",
}

HINDI_TO_ENGLISH_KEYWORDS = {
    # Devanagari Hindi
    "कोर्स": "course",
    "पाठ्यक्रम": "course",
    "विषय": "course",
    "डिग्री": "degree",
    "पढ़ाई": "course",
    "शिक्षक": "teacher",
    "टीचर": "teacher",
    "प्रोफेसर": "teacher",
    "फैकल्टी": "teacher",
    "फीस": "fee",
    "शुल्क": "fee",
    "पैसा": "fee",
    "पैसे": "fee",
    "पेमेंट": "fee",
    "कहाँ": "where",
    "कहां": "where",
    "स्थान": "location",
    "पता": "location",
    "मैप": "location",
    "नक्शा": "location",
    "हेल्पडेस्क": "desk",
    "नोटिस": "notice",
    "सूचना": "notice",
    "परीक्षा": "exam",
    "इवेंट": "event",
    "कार्यक्रम": "event",
    "गतिविधि": "activity",
    "मीटिंग": "meeting",
    "मुलाकात": "meeting",
    "शिकायत": "complaint",
    "समस्या": "complaint",
    "एडमिशन": "admission",
    "प्रवेश": "admission",
    "दाखिला": "admission",
    "सब": "summary",
    "सभी": "summary",
    # Romanized Hinglish
    "padhai": "course",
    "shikshak": "teacher",
    "shulk": "fee",
    "paisa": "fee",
    "paise": "fee",
    "kaha": "where",
    "kahan": "where",
    "jagah": "location",
    "suchna": "notice",
    "pariksha": "exam",
    "karyakram": "event",
    "shikayat": "complaint",
    "samasya": "complaint",
    "pravesh": "admission",
    "dakhila": "admission",
    "sab": "summary",
    "sabhi": "summary",
}


def _extract_keywords(question: str) -> list[str]:
    lowered = question.lower()
    ascii_words = re.findall(r"[a-z0-9]+", lowered)
    unicode_tokens = re.findall(r"[^\s\.,?!;:\"'()\[\]{}]+", lowered)

    result: list[str] = []
    for tok in unicode_tokens:
        mapped = HINDI_TO_ENGLISH_KEYWORDS.get(tok)
        if mapped and mapped not in result:
            result.append(mapped)

    for w in ascii_words:
        mapped = HINDI_TO_ENGLISH_KEYWORDS.get(w, w)
        if len(mapped) >= 2 and mapped not in STOP_WORDS and mapped not in result:
            result.append(mapped)
    return result


def _is_postgresql(db: Session) -> bool:
    bind = db.get_bind()
    return bind is not None and bind.dialect.name == "postgresql"


def _build_search_filter(db: Session, columns: list, keywords: list[str], query_text: str):
    """Combine keyword ILIKE filters with PostgreSQL tsvector full-text search when on PostgreSQL."""
    filters = []
    for kw in keywords[:6]:
        pattern = f"%{kw}%"
        for col in columns:
            filters.append(col.ilike(pattern))

    if _is_postgresql(db) and query_text.strip() and columns:
        doc_expr = func.coalesce(columns[0], "")
        for col in columns[1:]:
            doc_expr = doc_expr + " " + func.coalesce(col, "")
        ts_vec = func.to_tsvector("english", doc_expr)
        ts_query = func.plainto_tsquery("english", query_text.strip())
        filters.append(ts_vec.op("@@")(ts_query))

    return or_(*filters)


# --- Fixed Python Database Functions (NO LLM-generated SQL) ---


def fetch_matching_courses(db: Session, keywords: list[str], query_text: str = "") -> list[str]:
    """Fixed ORM query for courses matching keywords, PostgreSQL tsvector, or general degree questions."""
    if not keywords:
        return []
    search_filter = _build_search_filter(
        db,
        [Course.title, Course.code, Course.description],
        keywords,
        query_text or " ".join(keywords),
    )
    rows = (
        db.query(Course)
        .options(joinedload(Course.department), joinedload(Course.teacher))
        .filter(search_filter)
        .limit(10)
        .all()
    )
    if not rows and any(w in COURSE_INTENT_WORDS for w in keywords):
        rows = (
            db.query(Course)
            .options(joinedload(Course.department), joinedload(Course.teacher))
            .order_by(Course.code.asc())
            .limit(10)
            .all()
        )
    return [
        (
            f"{c.code} — {c.title} (Semester {c.semester}, {c.credits} credits, "
            f"{c.department.name if c.department else 'General'})"
            + (f": {c.description}" if c.description else "")
        )
        for c in rows
    ]


def fetch_matching_teachers(db: Session, keywords: list[str], query_text: str = "") -> list[str]:
    """Fixed ORM query for teacher details matching keywords, PostgreSQL tsvector, or general faculty questions."""
    if not keywords:
        return []
    search_filter = _build_search_filter(
        db,
        [User.full_name, TeacherProfile.designation, TeacherProfile.qualification],
        keywords,
        query_text or " ".join(keywords),
    )
    rows = (
        db.query(TeacherProfile)
        .join(TeacherProfile.user)
        .options(joinedload(TeacherProfile.user), joinedload(TeacherProfile.department))
        .filter(search_filter)
        .limit(10)
        .all()
    )
    if not rows and any(w in TEACHER_INTENT_WORDS for w in keywords):
        rows = (
            db.query(TeacherProfile)
            .join(TeacherProfile.user)
            .options(joinedload(TeacherProfile.user), joinedload(TeacherProfile.department))
            .limit(10)
            .all()
        )
    return [
        (
            f"{t.user.full_name} ({t.designation}, "
            f"{t.department.name if t.department else 'General'}, "
            f"Office: {t.office_room or 'N/A'}, Email: {t.user.email})"
        )
        for t in rows
    ]


def fetch_public_notices(
    db: Session, role: str, keywords: list[str], query_text: str = ""
) -> list[str]:
    """Fixed ORM query for notices visible to the given role."""
    allowed_roles = ["all", "visitor"]
    if role != "visitor":
        allowed_roles.append(role)

    query = db.query(Notice).filter(Notice.target_role.in_(allowed_roles))
    if "notice" not in keywords and "notices" not in keywords and keywords:
        search_filter = _build_search_filter(
            db,
            [Notice.title, Notice.content],
            keywords[:5],
            query_text or " ".join(keywords),
        )
        query = query.filter(search_filter)

    rows = query.order_by(Notice.created_at.desc()).limit(5).all()
    return [f"Notice ({n.target_role}): {n.title} - {n.content}" for n in rows]


def fetch_events_and_activities(
    db: Session, keywords: list[str], query_text: str = ""
) -> list[str]:
    """Fixed ORM query for upcoming events and activities."""
    query = db.query(EventActivity)
    if not any(w in keywords for w in ("event", "events", "activity", "activities")) and keywords:
        search_filter = _build_search_filter(
            db,
            [EventActivity.title, EventActivity.description],
            keywords[:5],
            query_text or " ".join(keywords),
        )
        query = query.filter(search_filter)

    rows = query.order_by(EventActivity.event_date.asc()).limit(5).all()
    return [
        f"{e.kind.title()}: {e.title} on {e.event_date.strftime('%Y-%m-%d %H:%M')} at {e.location or 'TBA'}"
        for e in rows
    ]


def _score_fact(text: str, keywords: list[str], bonus: int = 0) -> int:
    """Rank facts by keyword overlap so the most relevant result appears first."""
    lowered = text.lower()
    matches = sum(1 for kw in keywords if kw in lowered)
    return matches * 10 + bonus


def fetch_matching_locations(
    db: Session,
    keywords: list[str],
    is_where_question: bool,
) -> list[str]:
    """Fixed ORM query for campus help desk locations and phone numbers."""
    rows = db.query(CampusLocation).order_by(CampusLocation.id.asc()).all()
    locations = rows if rows else DEFAULT_HELP_DESKS

    formatted = [
        f"Campus Location: {loc.name} - {loc.building} | Phone: {loc.phone} | Hours: {loc.hours}"
        for loc in locations
    ]
    if not keywords:
        return formatted if is_where_question else []

    matched = [
        item for item in formatted if any(kw in item.lower() for kw in keywords)
    ]
    if matched:
        return matched
    generic_location_words = {
        "desk", "desks", "help", "location", "locations", "campus", "office", "phone", "map",
    }
    if is_where_question and (not keywords or any(kw in generic_location_words for kw in keywords)):
        return formatted
    return []


def fetch_kb_documents(
    db: Session, role: str, keywords: list[str], query_text: str = ""
) -> list[str]:
    """Fixed ORM query for admin-managed knowledge base articles."""
    if not keywords:
        return []
    query = db.query(KBDocument)
    if role == "visitor":
        query = query.filter(KBDocument.is_public.is_(True))

    search_filter = _build_search_filter(
        db,
        [KBDocument.title, KBDocument.content],
        keywords[:5],
        query_text or " ".join(keywords),
    )
    rows = query.filter(search_filter).limit(5).all()
    return [f"FAQ [{d.category}] {d.title}: {d.content}" for d in rows]


def fetch_student_private_data(db: Session, student_id: int, keywords: list[str]) -> tuple[list[str], list[str]]:
    """Fixed ORM queries for a student's own fees, meetings, complaints, and signed-up events."""
    facts: list[str] = []
    sources: list[str] = []
    wants_summary = any(w in STUDENT_SUMMARY_WORDS for w in keywords)

    if wants_summary or any(w in keywords for w in ("fee", "fees", "tuition", "payment", "due", "paid", "rupees")):
        fees = db.query(FeeRecord).filter(FeeRecord.student_id == student_id).all()
        sources.append("student_fees")
        if fees:
            for f in fees:
                facts.append(
                    f"Your {f.semester} fee is ₹{f.amount:.2f} (Status: {f.status}"
                    + (f", {f.description}" if f.description else "")
                    + ")."
                )
        elif not wants_summary:
            facts.append("You currently have no fee records on file.")

    if wants_summary or any(w in keywords for w in ("meeting", "meetings", "appointment", "appointments", "slot")):
        meetings = (
            db.query(MeetingBooking)
            .options(joinedload(MeetingBooking.teacher))
            .filter(MeetingBooking.student_id == student_id)
            .all()
        )
        sources.append("student_meetings")
        if meetings:
            for m in meetings:
                facts.append(
                    f"You have a meeting with {m.teacher.full_name if m.teacher else 'your teacher'} "
                    f"on {m.slot_time.strftime('%Y-%m-%d at %H:%M')} for '{m.topic}' ({m.status})."
                )
        elif not wants_summary:
            facts.append("You have no teacher meetings booked.")

    if wants_summary or any(w in keywords for w in ("complaint", "complaints", "issue", "issues", "problem")):
        complaints = db.query(Complaint).filter(Complaint.student_id == student_id).all()
        sources.append("student_complaints")
        if complaints:
            for c in complaints:
                facts.append(
                    f"Your complaint '{c.subject}' is currently {c.status}"
                    + (f" (Admin reply: {c.admin_reply})" if c.admin_reply else "")
                    + "."
                )
        elif not wants_summary:
            facts.append("You have not submitted any complaints.")

    if wants_summary or any(w in keywords for w in ("event", "events", "activity", "activities", "joined", "signup")):
        my_events = (
            db.query(EventActivity)
            .join(EventRegistration, EventRegistration.event_id == EventActivity.id)
            .filter(EventRegistration.student_id == student_id)
            .all()
        )
        if my_events:
            sources.append("student_events")
            for ev in my_events:
                facts.append(
                    f"You are signed up for {ev.title} on {ev.event_date.strftime('%Y-%m-%d at %H:%M')} "
                    f"at {ev.location or 'campus'}."
                )

    return facts, sources


def fetch_teacher_private_data(db: Session, teacher_id: int, keywords: list[str]) -> tuple[list[str], list[str]]:
    """Fixed ORM query for a teacher's own booked meetings."""
    if not any(w in keywords for w in ("meeting", "meetings", "appointment", "schedule")):
        return [], []
    meetings = (
        db.query(MeetingBooking)
        .options(joinedload(MeetingBooking.student))
        .filter(MeetingBooking.teacher_id == teacher_id)
        .all()
    )
    if not meetings:
        return ["You have no student meetings booked."], ["teacher_meetings"]
    return [
        f"Meeting with student {m.student.full_name if m.student else 'Student'} "
        f"at {m.slot_time.strftime('%Y-%m-%d %H:%M')} - {m.topic} ({m.status})"
        for m in meetings
    ], ["teacher_meetings"]


def fetch_admin_summary(db: Session, keywords: list[str]) -> tuple[list[str], list[str]]:
    """Fixed ORM summary counts for admins."""
    if not any(w in keywords for w in ("pending", "summary", "admission", "admissions", "ticket", "tickets", "complaint", "complaints")):
        return [], []
    pending_adm = db.query(AdmissionApplication).filter(AdmissionApplication.status == "pending").count()
    open_complaints = db.query(Complaint).filter(Complaint.status != "resolved").count()
    open_tickets = db.query(SupportTicket).filter(SupportTicket.status != "resolved").count()
    return [
        f"Admin Summary: {pending_adm} pending admissions, {open_complaints} open complaints, {open_tickets} open help tickets."
    ], ["admin_summary"]


# --- LLM Calls (Gemini API / Ollama) ---


def call_llm_with_facts(
    question: str,
    facts: list[str],
    history: list[ChatTurn] | None = None,
) -> str | None:
    """Ask Gemini API or Ollama to answer strictly from the provided database facts."""
    settings = get_settings()
    history_block = ""
    if history:
        turns = "\n".join(
            f"{'User' if t.role == 'user' else 'Assistant'}: {t.content}"
            for t in history[-6:]
        )
        history_block = f"\nRECENT CONVERSATION:\n{turns}\n"

    prompt = (
        "You are a helpful, friendly college mentor ('Sir') at the AI Help Desk. "
        "Give a clear, direct, natural answer to the student or visitor using ONLY the FACTS below. "
        "Reply in the same language the user used or requested (for example, reply in natural Hindi "
        "if the user writes in Hindi or asks for Hindi; otherwise reply in English). "
        "Do NOT mention database queries, search keywords, or internal labels, and do NOT invent facts. "
        "If the facts do not answer the question, reply exactly: CANNOT_ANSWER.\n\n"
        "FACTS:\n"
        + "\n".join(f"- {fact}" for fact in facts)
        + history_block
        + f"\nQUESTION: {question}"
    )

    try:
        if settings.ai_provider.lower() == "ollama":
            res = httpx.post(
                f"{settings.ollama_url.rstrip('/')}/api/chat",
                json={
                    "model": "llama3.2",
                    "messages": [{"role": "user", "content": prompt}],
                    "stream": False,
                },
                timeout=15.0,
            )
            res.raise_for_status()
            return res.json()["message"]["content"].strip()

        # Default: Gemini API (only called when a real API key is configured)
        if not settings.ai_api_key or settings.ai_api_key == "your-gemini-api-key-here":
            return None

        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{settings.gemini_model}:generateContent"
        )
        res = httpx.post(
            url,
            headers={
                "x-goog-api-key": settings.ai_api_key,
                "Content-Type": "application/json",
            },
            json={"contents": [{"parts": [{"text": prompt}]}]},
            timeout=15.0,
        )
        res.raise_for_status()
        candidates = res.json().get("candidates", [])
        if candidates:
            parts = candidates[0].get("content", {}).get("parts", [])
            if parts:
                return parts[0].get("text", "").strip()
    except httpx.HTTPStatusError as exc:
        logger.warning(
            "AI provider %s returned HTTP %s",
            settings.ai_provider,
            exc.response.status_code,
        )
        return None
    except Exception as exc:
        logger.warning(
            "AI provider %s request failed (%s)",
            settings.ai_provider,
            type(exc).__name__,
        )
        return None
    return None


def answer_helpdesk_question(
    db: Session,
    question: str,
    current_user: User | None,
    history: list[ChatTurn] | None = None,
) -> tuple[str, bool, bool, list[str]]:
    """
    Answer a user question strictly from fixed Python DB functions, enforcing role checks.
    Returns (answer, can_answer, offer_ticket, sources).
    """
    role = current_user.role if current_user is not None else "visitor"
    lowered_tokens = set(re.findall(r"[a-zA-Z0-9]+", question.lower()))
    keywords = _extract_keywords(question)
    is_where_question = "where" in lowered_tokens or "where" in keywords
    recent_history = (history or [])[-6:]
    search_query = question

    # Enrich short follow-up questions with keywords from the previous user turn
    if len(keywords) <= 2 and recent_history:
        for turn in reversed(recent_history):
            if turn.role == "user":
                prev_kw = _extract_keywords(turn.content)
                for kw in prev_kw:
                    if kw not in keywords:
                        keywords.append(kw)
                search_query = f"{question} {turn.content}"
                break

    # Role guard: visitors may view public fee info, but never personal records
    asks_personal_pronoun = bool(lowered_tokens & {"my", "mine"})
    personal_only_words = {"complaint", "complaints", "meeting", "meetings"}
    fee_words = {"fee", "fees", "tuition", "due", "paid"}
    if role == "visitor" and (
        bool(lowered_tokens & personal_only_words)
        or (asks_personal_pronoun and bool(lowered_tokens & (fee_words | personal_only_words)))
    ):
        answer = (
            "Your personal fees, meetings, and complaints are private. "
            "Please log in with your student or teacher account to view your personal records."
        )
        _log_chat(db, current_user, role, question, answer, can_answer=False)
        return answer, False, True, []

    scored_facts: list[tuple[int, str]] = []
    sources: list[str] = []

    def add_facts(items: list[str], source_name: str, bonus: int = 0) -> None:
        if not items:
            return
        sources.append(source_name)
        for item in items:
            scored_facts.append((_score_fact(item, keywords, bonus=bonus), item))

    # 1. Role-specific private data (only for the authenticated owner)
    if role == UserRole.STUDENT.value and current_user is not None:
        priv_facts, priv_sources = fetch_student_private_data(db, current_user.id, keywords)
        for src in priv_sources:
            sources.append(src)
        for item in priv_facts:
            scored_facts.append((_score_fact(item, keywords, bonus=20), item))
    elif role == UserRole.TEACHER.value and current_user is not None:
        priv_facts, priv_sources = fetch_teacher_private_data(db, current_user.id, keywords)
        for src in priv_sources:
            sources.append(src)
        for item in priv_facts:
            scored_facts.append((_score_fact(item, keywords, bonus=20), item))
    elif role == UserRole.ADMIN.value and current_user is not None:
        priv_facts, priv_sources = fetch_admin_summary(db, keywords)
        for src in priv_sources:
            sources.append(src)
        for item in priv_facts:
            scored_facts.append((_score_fact(item, keywords, bonus=20), item))

    # 2. Public / role-scoped campus data via fixed ORM functions
    add_facts(fetch_matching_courses(db, keywords, search_query), "courses", bonus=5)
    add_facts(fetch_matching_teachers(db, keywords, search_query), "teachers", bonus=5)
    add_facts(
        fetch_matching_locations(db, keywords, is_where_question),
        "locations",
        bonus=15 if is_where_question else 5,
    )
    add_facts(fetch_kb_documents(db, role, keywords, search_query), "kb_documents", bonus=8)

    if any(w in NOTICE_INTENT_WORDS for w in keywords) or not scored_facts:
        add_facts(fetch_public_notices(db, role, keywords, search_query), "notices", bonus=2)

    if any(w in EVENT_INTENT_WORDS for w in keywords) or not scored_facts:
        add_facts(fetch_events_and_activities(db, keywords, search_query), "events", bonus=2)

    if not scored_facts:
        answer = (
            "I could not find an answer to that in our database. "
            "Would you like to create a help ticket so an admin can assist you?"
        )
        _log_chat(db, current_user, role, question, answer, can_answer=False)
        return answer, False, True, []

    # Rank most relevant facts first
    scored_facts.sort(key=lambda pair: pair[0], reverse=True)
    facts = [item for _, item in scored_facts]

    llm_answer = (
        call_llm_with_facts(question, facts, history=recent_history)
        if recent_history
        else call_llm_with_facts(question, facts)
    )
    if llm_answer is not None:
        if "CANNOT_ANSWER" in llm_answer:
            answer = (
                "I could not find a complete answer in our records. "
                "Would you like to create a help ticket?"
            )
            _log_chat(db, current_user, role, question, answer, can_answer=False)
            return answer, False, True, sources
        _log_chat(db, current_user, role, question, llm_answer, can_answer=True)
        return llm_answer, True, False, sources

    # Deterministic teacher-style fallback when AI_API_KEY is not configured / Ollama is offline:
    # give a direct, natural answer using only the most relevant results
    top_score = scored_facts[0][0]
    limit = 6 if (role == UserRole.STUDENT.value and any(w in STUDENT_SUMMARY_WORDS for w in keywords)) else 3
    relevant_facts = [
        item for score, item in scored_facts if score >= max(1, top_score - 5)
    ][:limit]

    cleaned_lines: list[str] = []
    for item in relevant_facts:
        line = re.sub(r"^(Campus Location:|FAQ \[[^\]]+\]\s*[^:]+:|Notice \([^)]+\):)\s*", "", item)
        cleaned_lines.append(line)

    if len(cleaned_lines) == 1:
        fallback_answer = cleaned_lines[0]
    else:
        fallback_answer = "Sure, here are the details:\n" + "\n".join(f"- {line}" for line in cleaned_lines)

    _log_chat(db, current_user, role, question, fallback_answer, can_answer=True)
    return fallback_answer, True, False, sources


def _log_chat(
    db: Session,
    current_user: User | None,
    role: str,
    question: str,
    answer: str,
    can_answer: bool,
) -> None:
    log = ChatLog(
        user_id=current_user.id if current_user is not None else None,
        role=role,
        question=question,
        answer=answer[:2000],
        can_answer=can_answer,
    )
    db.add(log)
    db.commit()
