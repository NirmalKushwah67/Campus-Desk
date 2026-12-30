import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.main import app, init_database

client = TestClient(app)


def test_health_route():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "app": "Campus Desk"}


def test_web_pages_serve_html():
    for path in ("/", "/login", "/admin"):
        res = client.get(path)
        assert res.status_code == 200
        assert "Campus Desk" in res.text


def test_favicon_served():
    res = client.get("/favicon.ico")
    assert res.status_code == 200
    assert len(res.content) > 0


def test_startup_raises_database_error_instead_of_hiding_it(monkeypatch, caplog):
    def broken_create_all(*args, **kwargs):
        raise OperationalError("SELECT 1", {}, Exception("connection refused"))

    monkeypatch.setattr("app.main.Base.metadata.create_all", broken_create_all)
    with caplog.at_level("ERROR"):
        with pytest.raises(OperationalError):
            init_database()
    assert "Database startup failed" in caplog.text
