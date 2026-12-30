# Campus Desk — College Management System with AI Help Desk

An EdTech SaaS portal for **IPS Academy, Indore**, built with **Python**, **FastAPI**, **PostgreSQL**, **SQLAlchemy**, **HTML**, **CSS**, and **JavaScript**.

## Key Features
- **Academic Directory:** Browse and search programs, courses, and departments.
- **Online Admissions:** Submit applications with document uploads and check status using a tracking code.
- **Events & Notices:** View campus notices and sign up for upcoming events and activities.
- **Student & Teacher Portals:** View fee records, book 30-minute teacher meeting slots, and submit/track complaints.
- **Admin Dashboard:** Manage departments, courses, teachers, admissions, notices, events, fees, complaints, campus map locations, and AI knowledge base entries.
- **AI Help Desk:** Multi-turn Q&A powered by Gemini or Ollama, grounded strictly in PostgreSQL (`tsvector` full-text search + fixed ORM queries) with automatic help-ticket escalation.
- **Interactive Campus Map:** Leaflet + OpenStreetMap view of campus help desks, hours, and phone numbers.

## Setup From Scratch

1. **Create & activate a virtual environment**
   ```powershell
   cd campusdesk
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

2. **Install dependencies**
   ```powershell
   pip install -r requirements.txt
   ```

3. **Create the PostgreSQL database**
   ```sql
   CREATE DATABASE campusdesk;
   ```

4. **Configure `.env`**
   Copy `.env.example` to `.env` and fill in your local PostgreSQL connection string, a randomly generated `SECRET_KEY` (at least 32 characters), and your AI provider settings (`AI_PROVIDER=gemini` with `GEMINI_MODEL=gemini-3.5-flash-lite` or `AI_PROVIDER=ollama`). Never commit `.env` or share credentials publicly.

5. **Start the server**
   ```powershell
   uvicorn app.main:app --reload --host 127.0.0.1 --port 8002
   ```
   Open `http://127.0.0.1:8002` in your browser (API docs at `/docs`).

6. **Run tests**
   ```powershell
   pytest -v
   ```
