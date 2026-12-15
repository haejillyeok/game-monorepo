import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from bootstrap.presence import recover, sweep
from domains.rooms.application.presence import CONNECT_SECONDS, RoomPresence
from domains.rooms.infrastructure.sql_repository import SQLRoomRepository
from domains.users.infrastructure.sql_repository import SQLUserRepository
from main import app

ROOMS = "/api/v1/rooms"


@pytest.fixture
def client(engine):
    with TestClient(app, base_url="https://game.test") as client:
        client.post("/api/v1/users")
        yield client


def create(client, name="별관"):
    return client.post(ROOMS, json={"name": name}).json()["data"]["id"]


def test_broken_room_does_not_block_recovery_or_expiry(client, engine):
    bad, good, overdue = create(client), create(client), create(client)
    with Session(engine) as session:
        session.execute(text("UPDATE rooms SET members = '[]' WHERE id = :id"), {"id": bad})
        session.commit()

    now = 0
    restarted = RoomPresence(lambda: now)
    restarted.expect((overdue, 10000000), deadline=1)
    now += 1
    recover(restarted)
    sweep(restarted)
    assert client.get(f"{ROOMS}/{overdue}").status_code == 404
    assert [room["id"] for room in client.get(ROOMS).json()["data"]] == [good]
    now += CONNECT_SECONDS
    sweep(restarted)
    assert client.get(f"{ROOMS}/{good}").status_code == 404


def test_start_checks_expired_guests_before_periodic_sweep(client):
    room_id = create(client)
    url = f"{ROOMS}/{room_id}"
    host = client.cookies["guest_session"]
    client.post("/api/v1/users")
    client.post(f"{url}/join")
    client.put(f"{url}/ready", json={"ready": True})
    client.cookies.clear()
    client.cookies.set("guest_session", host)
    presence = client.app_state["presence"]
    presence.get((room_id, 10000001)).deadline = 0
    response = client.post(f"{url}/start")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "ROOM_NOT_READY"
    room = client.get(url).json()["data"]
    assert room["status"] == "waiting" and len(room["members"]) == 1


@pytest.mark.parametrize("persistent", [False, True])
def test_quick_join_retries_stale_version(client, monkeypatch, persistent):
    room_id = create(client)
    client.post("/api/v1/users")
    update = SQLRoomRepository.update
    calls = []

    def conflict(repository, record):
        calls.append(record.id)
        return False if persistent or len(calls) == 1 else update(repository, record)

    monkeypatch.setattr(SQLRoomRepository, "update", conflict)
    response = client.post(f"{ROOMS}/quick-join")
    if persistent:
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "ROOM_VERSION_CONFLICT"
    else:
        assert response.json()["data"] == room_id
    assert calls == [room_id, room_id]


def test_search_pagination_and_literal_characters(client):
    create(client, "첫 객실")
    first = create(client, "ABC%_1")
    second = create(client, "abc%_2")
    for offset, expected in enumerate((first, second)):
        params = {"q": "aBc%_", "limit": 1, "offset": offset}
        assert [r["id"] for r in client.get(ROOMS, params=params).json()["data"]] == [expected]
    assert client.get(ROOMS, params={"limit": 0}).status_code == 422


def test_quick_join_keeps_next_candidate_when_first_room_closes(client, monkeypatch):
    first, second = create(client), create(client)
    client.post("/api/v1/users")
    monkeypatch.setattr("domains.rooms.application.coordinator.CANDIDATE_PAGE", 1)
    find = SQLRoomRepository.find_by_id

    def close_before_join(repository, room_id):
        if room_id == first:
            with Session(repository.session.get_bind()) as concurrent:
                concurrent.execute(
                    text("UPDATE rooms SET deleted_at = CURRENT_TIMESTAMP WHERE id = :id"),
                    {"id": first},
                )
                concurrent.commit()
        return find(repository, room_id)

    monkeypatch.setattr(SQLRoomRepository, "find_by_id", close_before_join)
    assert client.post(f"{ROOMS}/quick-join").json()["data"] == second


def test_http_reuses_authentication_session(client, monkeypatch):
    sessions = []
    lookup = SQLUserRepository.find_by_id
    search = SQLRoomRepository.search

    def record_auth(repository, user_id):
        sessions.append(repository.session)
        return lookup(repository, user_id)

    def record_search(repository, *args):
        sessions.append(repository.session)
        return search(repository, *args)

    monkeypatch.setattr(SQLUserRepository, "find_by_id", record_auth)
    monkeypatch.setattr(SQLRoomRepository, "search", record_search)
    assert client.get(ROOMS).status_code == 200
    assert len(sessions) == 2 and sessions[0] is sessions[1]
