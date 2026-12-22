import pytest
from fastapi import HTTPException
from sqlalchemy.exc import OperationalError

from app import database
from main import health


def test_database_check_does_not_expose_connection_details(monkeypatch):
    class UnavailableEngine:
        def connect(self):
            raise OperationalError(
                "SELECT 1",
                {},
                Exception("password=private-value"),
            )

    monkeypatch.setattr(database, "engine", UnavailableEngine())

    with pytest.raises(RuntimeError, match="verify DATABASE_URL") as exc_info:
        database.check_database_connection()

    assert "private-value" not in str(exc_info.value)


def test_health_returns_service_unavailable_when_database_is_down(monkeypatch):
    def database_unavailable():
        raise RuntimeError("Database unavailable")

    monkeypatch.setattr("main.check_database_connection", database_unavailable)

    with pytest.raises(HTTPException) as exc_info:
        health()

    assert exc_info.value.status_code == 503
    assert exc_info.value.detail == "Database unavailable"


def test_health_returns_ok_when_database_is_available(monkeypatch):
    monkeypatch.setattr("main.check_database_connection", lambda: None)

    assert health() == {"status": "ok"}
