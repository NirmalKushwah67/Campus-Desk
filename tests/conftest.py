import os

# Use a dedicated test-only SECRET_KEY before importing app modules
os.environ["SECRET_KEY"] = "test-only-jwt-secret-key-at-least-32-chars!"

from app.core.config import get_settings

get_settings.cache_clear()

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.database import Base, get_db
from app.main import app
from app.routers.auth import clear_login_attempts


@pytest.fixture(autouse=True)
def _reset_login_attempts():
    clear_login_attempts()
    yield
    clear_login_attempts()


@pytest.fixture()
def db_session():
    """Provide an isolated in-memory SQLite session for tests."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(db_session, monkeypatch):
    """Provide a TestClient wired to the isolated test database."""
    monkeypatch.setattr("app.main.init_database", lambda: None)

    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
