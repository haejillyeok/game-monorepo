import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from bootstrap.users import get_user_service
from domains.users.application.repository import UserRecord
from domains.users.domain.errors import InvalidDisplayNameError, UserDeletedError
from domains.users.domain.user import User
from domains.users.infrastructure.sql_repository import SQLUserRepository
from main import app


JWT_SECRET = "a" * 32
ME_URL = "/api/v1/users/me"


def test_user_repository_leaves_commit_to_caller(engine):
    with Session(engine) as session:
        repository = SQLUserRepository(session)
        user_id = repository.insert("민지", "ABC123")
        assert repository.insert("수민", "ABC123") is None
        assert repository.find_by_id(user_id) == UserRecord(user_id, "민지", "ABC123")
        session.rollback()

        persisted = repository.find_by_id(user_id)
        assert (persisted is not None) == (engine.dialect.name == "cloudflare_d1")


def test_user_service_round_trip(engine):
    with Session(engine) as session:
        service = get_user_service(session)
        assert service.find_by_id(10000000) is None
        user = service.create_guest()
        assert user.id == 10000000
        updated = User(user.id, "수민", user.tag)
        service.save(updated)
    with Session(engine) as session:
        assert get_user_service(session).find_by_id(user.id) == updated
        assert session.scalar(text("SELECT COUNT(*) FROM users")) == 1


def test_failed_statement_and_rollback(engine):
    with Session(engine) as session:
        session.execute(text("INSERT INTO users (display_name, tag) VALUES ('민지', '0001AB')"))
        with pytest.raises(DBAPIError):
            session.execute(text("INSERT INTO users (display_name, tag) VALUES ('민지', '0001AB')"))
        session.rollback()
        expected = 1 if engine.dialect.name == "cloudflare_d1" else 0
        assert session.scalar(text("SELECT COUNT(*) FROM users")) == expected


def test_get_user_route(engine):
    with Session(engine) as session:
        user = get_user_service(session).create_guest()

    with TestClient(app) as client:
        response = client.get(f"/api/v1/users/{user.display_name}%23{user.tag.lower()}")
        assert response.status_code == 200
        assert response.json()["data"]["public_id"] == user.public_id
        assert client.get("/api/v1/users/10000000").status_code == 422
        missing = client.get("/api/v1/users/다른사람%230001AB")
        assert missing.status_code == 404
        assert missing.json() == {
            "error": {"code": "USER_NOT_FOUND", "detail": "사용자를 찾을 수 없습니다."}
        }


def test_create_and_get_user(engine, monkeypatch):
    monkeypatch.setattr("domains.users.application.service.generate_name", lambda: "졸린 토끼")
    with TestClient(app) as client:
        response = client.post("/api/v1/users")
        assert response.status_code == 201
        user = response.json()["data"]
        assert set(user) == {"public_id", "display_name", "tag"}
        assert user["display_name"] == "졸린 토끼"
        assert user["public_id"] == f"졸린 토끼#{user['tag']}"
        tag = user["tag"]
        assert len(tag) == 6 and tag.isascii() and tag.isalnum() and tag == tag.upper()

        other = client.post("/api/v1/users", json={})
        assert other.status_code == 201
        assert other.json()["data"]["display_name"] == user["display_name"]
        assert other.json()["data"]["tag"] != tag


def test_invalid_user_is_not_saved(engine):
    with TestClient(app) as client:
        for body in ({"display_name": "민지"}, {"tag": "AB1234"}, {"id": "given"}):
            assert client.post("/api/v1/users", json=body).status_code == 422
    with Session(engine) as session:
        assert session.scalar(text("SELECT COUNT(*) FROM users")) == 0


def test_whitespace_only_names_are_rejected(engine):
    whitespace = "".join(chr(i) for i in range(0x110000) if chr(i).isspace())
    with Session(engine) as session:
        for name in (" ", "\t", "\u3000", whitespace):
            with pytest.raises(InvalidDisplayNameError):
                User(10000000, name, "ABC123")
            with pytest.raises(DBAPIError):
                session.execute(
                    text("INSERT INTO users (tag, display_name) VALUES ('1234AB', :name)"),
                    {"name": name},
                )
            session.rollback()


def test_global_tag_collision_and_deleted_user(engine, monkeypatch):
    names = iter(["민지", "수민", "가람"])
    tags = iter(["A1B2C3", "A1B2C3", "123456", "A1B2C3", "ABCDEF"])
    monkeypatch.setattr("domains.users.application.service.generate_name", names.__next__)
    monkeypatch.setattr("domains.users.application.service.generate_tag", tags.__next__)
    with Session(engine) as session:
        service = get_user_service(session)
        first = service.create_guest()
        second = service.create_guest()
        assert first.public_id == "민지#A1B2C3"
        assert second.public_id == "수민#123456"
        assert service.find_by_public_id("민지#a1B2c3") == first
        assert service.find_by_public_id("수민#a1b2c3") is None
        service.delete(first.id)
        third = service.create_guest()
        assert third.public_id == "가람#ABCDEF"
        assert service.find_by_public_id(first.public_id) is None


def test_user_timestamps_and_soft_delete(engine):
    with Session(engine) as session:
        service = get_user_service(session)
        user = service.create_guest()
        query = text("SELECT * FROM users WHERE id = 10000000")
        created = session.execute(query).one()
        assert created.created_at == created.updated_at
        assert created.deleted_at is None

        # 초 단위 시계에 의존하지 않도록 과거 시각을 지정한다.
        past = "2000-01-01 00:00:00"
        session.execute(text("UPDATE users SET created_at = :t, updated_at = :t"), {"t": past})
        service.save(User(user.id, "수민", user.tag))
        updated = session.execute(query).one()
        assert updated.created_at == past
        assert updated.updated_at > past

        session.execute(text("UPDATE users SET updated_at = :t"), {"t": past})
        service.delete(user.id)
        deleted = session.execute(query).one()
        assert deleted.created_at == past
        assert deleted.deleted_at == deleted.updated_at > past
        assert service.find_by_id(user.id) is None

        session.execute(text("UPDATE users SET deleted_at = :t, updated_at = :t"), {"t": past})
        service.delete(user.id)
        with pytest.raises(UserDeletedError):
            service.save(user)
        retained = session.execute(query).one()
        assert retained.deleted_at == retained.updated_at == past
        assert retained.display_name == "수민"

    with TestClient(app) as client:
        assert client.get(f"/api/v1/users/수민%23{user.tag}").status_code == 404


def test_invalid_stored_user_is_a_server_error(engine):
    with TestClient(app, base_url="https://game.test", raise_server_exceptions=False) as client:
        client.post("/api/v1/users")
        with Session(engine) as session:
            session.execute(text("UPDATE users SET display_name = '잘못#된 이름'"))
            session.commit()

        response = client.get(ME_URL)
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "INTERNAL_ERROR"


def test_guest_cookie_and_identity(engine):
    with TestClient(app, base_url="https://game.test") as client:
        created = client.post("/api/v1/users")
        current = client.get(ME_URL)
        cookie = created.headers["set-cookie"].lower()
        token = client.cookies["guest_session"]
        claims = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])

    assert current.status_code == 200
    assert current.json() == created.json()
    assert current.headers["cache-control"] == "no-store"

    assert all(flag in cookie for flag in ("httponly", "secure", "samesite=lax", "path=/api"))
    assert "max-age=604800" in cookie
    assert set(claims) == {"sub", "iat", "exp"}
    assert claims["sub"] == "10000000"
    assert claims["exp"] - claims["iat"] == 604800


def test_invalid_guest_sessions(engine):
    claims = {"sub": "10000000", "iat": 1, "exp": 4102444800}
    invalid_tokens = (
        None,
        "invalid",
        jwt.encode({**claims, "sub": "guest"}, JWT_SECRET, algorithm="HS256"),
        jwt.encode({**claims, "sub": "9" * 19}, JWT_SECRET, algorithm="HS256"),
        jwt.encode(claims, "b" * 32, algorithm="HS256"),
        jwt.encode({**claims, "exp": 1}, JWT_SECRET, algorithm="HS256"),
        jwt.encode({"sub": claims["sub"]}, JWT_SECRET, algorithm="HS256"),
    )

    with Session(engine) as session:
        get_user_service(session).create_guest()

    with TestClient(app) as client:
        for token in invalid_tokens:
            headers = {"Cookie": f"guest_session={token}"} if token else {}
            denied = client.get(ME_URL, headers=headers)

            assert denied.status_code == 401
            assert denied.json()["error"]["code"] == "USER_SESSION_REQUIRED"


def test_new_guest_replaces_cookie_and_deleted_guest_is_denied(engine):
    with TestClient(app, base_url="https://game.test") as client:
        client.post("/api/v1/users")
        second = client.post("/api/v1/users")
        current = client.get(ME_URL)

        assert current.json() == second.json()

        with Session(engine) as session:
            get_user_service(session).delete(10000001)

        assert client.get(ME_URL).status_code == 401


def test_local_guest_session_survives_failed_creation(engine):
    with TestClient(app, base_url="http://localhost:8000") as client:
        created = client.post("/api/v1/users")
        failed = client.post("/api/v1/users", json={"display_name": " "})
        current = client.get(ME_URL)

    assert failed.status_code == 422
    assert "set-cookie" not in failed.headers
    assert current.json() == created.json()


def test_repeated_tag_collisions_do_not_replace_user(engine, monkeypatch):
    monkeypatch.setattr("domains.users.application.service.generate_tag", lambda: "ABC123")
    with TestClient(app, base_url="https://game.test") as client:
        original = client.post("/api/v1/users")
        response = client.post("/api/v1/users")
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "USER_TAG_UNAVAILABLE"
        assert "set-cookie" not in response.headers
        assert client.get(ME_URL).json() == original.json()


@pytest.mark.parametrize("tag", ["AB123", "ABC1234", "가12345", "ß12345", "A1-B2C"])
def test_invalid_tag_is_rejected(tag):
    from domains.users.domain.errors import InvalidPublicIdError
    from domains.users.domain.user import split_public_id

    with pytest.raises(InvalidPublicIdError):
        split_public_id(f"민지#{tag}")
