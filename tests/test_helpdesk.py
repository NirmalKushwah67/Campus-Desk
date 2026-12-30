from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_password
from app.models.academic import Course
from app.models.services import FeeRecord
from app.models.user import User, UserRole


def _create_user(db: Session, email: str, role: UserRole) -> tuple[User, dict[str, str]]:
    user = User(
        full_name=f"{email.split('@')[0].title()}",
        email=email,
        password_hash=hash_password("secret123"),
        role=role.value,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token(subject=str(user.id), role=user.role)
    return user, {"Authorization": f"Bearer {token}"}


def test_chatbot_answers_from_db_via_fixed_functions(
    client: TestClient,
    db_session: Session,
    monkeypatch,
):
    # Ensure test does not hit an external API
    monkeypatch.setattr("app.services.ai_helpdesk.call_llm_with_facts", lambda q, f: None)

    _, admin_headers = _create_user(db_session, "admin_ai@campus.edu", UserRole.ADMIN)
    db_session.add(Course(title="Python Programming", code="CS105", semester=1, credits=4))
    db_session.commit()

    client.post(
        "/admin/kb",
        json={
            "title": "Library Hours",
            "content": "The campus library is open 8 AM to 8 PM Monday through Saturday.",
            "category": "general",
            "is_public": True,
        },
        headers=admin_headers,
    )

    course_chat = client.post("/helpdesk/chat", json={"question": "Tell me about Python course"})
    assert course_chat.status_code == 200
    data = course_chat.json()
    assert data["can_answer"] is True
    assert data["offer_ticket"] is False
    assert "CS105" in data["answer"]
    assert "courses" in data["sources"]

    kb_chat = client.post("/helpdesk/chat", json={"question": "What are the library hours?"})
    assert kb_chat.status_code == 200
    assert "8 AM to 8 PM" in kb_chat.json()["answer"]


def test_chatbot_enforces_role_for_private_data(
    client: TestClient,
    db_session: Session,
    monkeypatch,
):
    monkeypatch.setattr("app.services.ai_helpdesk.call_llm_with_facts", lambda q, f: None)

    stu_a, stu_a_headers = _create_user(db_session, "chat_a@campus.edu", UserRole.STUDENT)
    stu_b, _ = _create_user(db_session, "chat_b@campus.edu", UserRole.STUDENT)

    db_session.add(FeeRecord(student_id=stu_a.id, semester="Fall 2026", amount=1111.0, status="pending"))
    db_session.add(FeeRecord(student_id=stu_b.id, semester="Fall 2026", amount=9999.0, status="paid"))
    db_session.commit()

    # Visitor asking about fees is blocked from private data
    visitor_res = client.post("/helpdesk/chat", json={"question": "What are my fees?"})
    assert visitor_res.status_code == 200
    assert visitor_res.json()["can_answer"] is False
    assert visitor_res.json()["offer_ticket"] is True
    assert "1111" not in visitor_res.json()["answer"]
    assert "9999" not in visitor_res.json()["answer"]

    # Student A sees ONLY Student A's fee, never Student B's
    stu_res = client.post(
        "/helpdesk/chat",
        json={"question": "What are my fees?"},
        headers=stu_a_headers,
    )
    assert stu_res.status_code == 200
    assert stu_res.json()["can_answer"] is True
    assert "₹1111.00" in stu_res.json()["answer"]
    assert "9999" not in stu_res.json()["answer"]


def test_chatbot_offers_ticket_when_it_cannot_answer(
    client: TestClient,
    db_session: Session,
    monkeypatch,
):
    monkeypatch.setattr("app.services.ai_helpdesk.call_llm_with_facts", lambda q, f: None)
    _, admin_headers = _create_user(db_session, "admin_tk@campus.edu", UserRole.ADMIN)

    res = client.post(
        "/helpdesk/chat",
        json={"question": "Where is the secret moon base located?"},
    )
    assert res.status_code == 200
    assert res.json()["can_answer"] is False
    assert res.json()["offer_ticket"] is True

    # User creates a help ticket
    tk_res = client.post(
        "/helpdesk/tickets",
        json={
            "visitor_email": "visitor@example.com",
            "subject": "Question about campus shuttle",
            "message": "Does the shuttle run on Sundays?",
        },
    )
    assert tk_res.status_code == 201
    ticket_id = tk_res.json()["id"]

    # Admin resolves ticket
    resolve_res = client.patch(
        f"/admin/tickets/{ticket_id}",
        json={"status": "resolved", "admin_reply": "Yes, every hour."},
        headers=admin_headers,
    )
    assert resolve_res.status_code == 200
    assert resolve_res.json()["status"] == "resolved"


def test_helpdesk_page_serves_html(client: TestClient):
    res = client.get("/helpdesk")
    assert res.status_code == 200
    assert "AI Help Desk" in res.text


def test_visitor_sees_public_fee_info_and_where_searches_locations_ranked(
    client: TestClient,
    db_session: Session,
    monkeypatch,
):
    monkeypatch.setattr("app.services.ai_helpdesk.call_llm_with_facts", lambda q, f: None)
    _, admin_headers = _create_user(db_session, "admin_loc@campus.edu", UserRole.ADMIN)

    # Seed public fee policy KB doc
    client.post(
        "/admin/kb",
        json={
            "title": "Fee Payment Policy",
            "content": "Fall tuition fees are due December 15.",
            "category": "fees",
            "is_public": True,
        },
        headers=admin_headers,
    )

    # Visitor can see public fee policy
    pub_fee = client.post("/helpdesk/chat", json={"question": "What is the fee payment policy?"})
    assert pub_fee.status_code == 200
    assert pub_fee.json()["can_answer"] is True
    assert "December 15" in pub_fee.json()["answer"]

    # "Where" question searches campus locations and ranks the best match first
    where_res = client.post("/helpdesk/chat", json={"question": "Where is the School of Computers help desk?"})
    assert where_res.status_code == 200
    data = where_res.json()
    assert data["can_answer"] is True
    assert "locations" in data["sources"]
    assert "School of Computers (SOC) Help Desk" in data["answer"]
    assert "Main & IES Admission Help Desk" not in data["answer"]


def test_gemini_sends_key_in_header_not_url_and_logs_errors_without_key(
    monkeypatch,
    caplog,
):
    from app.core.config import get_settings
    from app.services.ai_helpdesk import call_llm_with_facts

    settings = get_settings()
    assert settings.gemini_model == "gemini-3.5-flash-lite"

    monkeypatch.setattr(settings, "ai_provider", "gemini")
    monkeypatch.setattr(settings, "ai_api_key", "super-secret-gemini-key")

    captured = {}

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"candidates": [{"content": {"parts": [{"text": "Answer from DB"}]}}]}

    def fake_post(url, headers=None, json=None, timeout=None):
        captured["url"] = url
        captured["headers"] = headers or {}
        return FakeResponse()

    monkeypatch.setattr("app.services.ai_helpdesk.httpx.post", fake_post)
    result = call_llm_with_facts("What is CS101?", ["Course CS101: Intro"])
    assert result == "Answer from DB"
    assert "super-secret-gemini-key" not in captured["url"]
    assert captured["url"].endswith("gemini-3.5-flash-lite:generateContent")
    assert captured["headers"].get("x-goog-api-key") == "super-secret-gemini-key"

    # Verify error logging never includes the API key
    def failing_post(url, headers=None, json=None, timeout=None):
        raise RuntimeError("boom with super-secret-gemini-key")

    monkeypatch.setattr("app.services.ai_helpdesk.httpx.post", failing_post)
    with caplog.at_level("WARNING"):
        err_result = call_llm_with_facts("What is CS101?", ["Course CS101: Intro"])
    assert err_result is None
    assert "AI provider gemini request failed" in caplog.text
    assert "super-secret-gemini-key" not in caplog.text


def test_student_natural_questions_get_direct_mentor_style_answer(
    client: TestClient,
    db_session: Session,
    monkeypatch,
):
    monkeypatch.setattr("app.services.ai_helpdesk.call_llm_with_facts", lambda q, f: None)
    stu, stu_headers = _create_user(db_session, "sir_stu@campus.edu", UserRole.STUDENT)
    db_session.add(Course(title="MCA (Master of Computer Applications)", code="MCA101", semester=1, credits=4))
    db_session.add(FeeRecord(student_id=stu.id, semester="Fall 2026", amount=1500.0, status="pending"))
    db_session.commit()

    deg_res = client.post(
        "/helpdesk/chat",
        json={"question": "What degrees are offered?"},
        headers=stu_headers,
    )
    assert deg_res.status_code == 200
    assert deg_res.json()["can_answer"] is True
    assert "MCA101" in deg_res.json()["answer"]
    assert "Here is what I found" not in deg_res.json()["answer"]

    sum_res = client.post(
        "/helpdesk/chat",
        json={"question": "Show me everything pending for me"},
        headers=stu_headers,
    )
    assert sum_res.status_code == 200
    assert sum_res.json()["can_answer"] is True
    assert "1500.00" in sum_res.json()["answer"]


def test_chatbot_multi_turn_history_and_postgres_tsvector(
    client: TestClient,
    db_session: Session,
    monkeypatch,
):
    from sqlalchemy.dialects import postgresql
    from app.services.ai_helpdesk import _build_search_filter

    # 1. Verify PostgreSQL full-text search (tsvector + plainto_tsquery) compiles cleanly
    monkeypatch.setattr("app.services.ai_helpdesk._is_postgresql", lambda _db: True)
    pg_expr = _build_search_filter(
        db_session,
        [Course.title, Course.description],
        ["python"],
        "python programming",
    )
    compiled_sql = str(pg_expr.compile(dialect=postgresql.dialect()))
    assert "to_tsvector" in compiled_sql
    assert "plainto_tsquery" in compiled_sql

    # 2. Verify multi-turn history is passed to LLM and enriches short follow-up questions
    monkeypatch.setattr("app.services.ai_helpdesk._is_postgresql", lambda _db: False)
    db_session.add(Course(title="B.Tech Artificial Intelligence", code="AI101", semester=1, credits=4))
    db_session.commit()

    captured = {}

    def fake_llm(question, facts, history=None):
        captured["question"] = question
        captured["facts"] = facts
        captured["history"] = history
        return "AI101 is a 4-credit, Semester 1 course."

    monkeypatch.setattr("app.services.ai_helpdesk.call_llm_with_facts", fake_llm)

    res = client.post(
        "/helpdesk/chat",
        json={
            "question": "How many credits?",
            "history": [
                {"role": "user", "content": "Tell me about AI101"},
                {"role": "assistant", "content": "AI101 is B.Tech Artificial Intelligence."},
            ],
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["can_answer"] is True
    assert "AI101" in data["answer"]
    assert len(captured["history"]) == 2
    assert any("AI101" in f for f in captured["facts"])
