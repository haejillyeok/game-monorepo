import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from bootstrap.users import get_user_repository
from domains.users.domain.user import User
from main import app


def test_repository(engine):
    user = User("user-1", "민지")
    updated = User(user.id, "수민")
    with Session(engine) as session:
        repo = get_user_repository(session)
        assert repo.find_by_id(user.id) is None
        repo.save(user)
        repo.save(updated)
    with Session(engine) as session:
        assert get_user_repository(session).find_by_id(user.id) == updated
        assert session.scalar(text("SELECT COUNT(*) FROM users")) == 1


def test_failed_statement_and_rollback(engine):
    with Session(engine) as session:
        session.execute(text("INSERT INTO users VALUES ('first', '민지')"))
        with pytest.raises(DBAPIError):
            session.execute(text("INSERT INTO users VALUES ('first', '민지')"))
        session.rollback()
        expected = 1 if engine.dialect.name == "cloudflare_d1" else 0
        assert session.scalar(text("SELECT COUNT(*) FROM users")) == expected


def test_get_user_route(engine):
    user = User("user-1", "민지")
    with Session(engine) as session:
        get_user_repository(session).save(user)

    with TestClient(app) as client:
        response = client.get("/api/v1/users/user-1")
        assert response.status_code == 200
        assert response.json() == {"id": "user-1", "display_name": "민지"}
        assert client.get("/api/v1/users/missing").status_code == 404
