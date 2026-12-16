import json

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from bootstrap.presence import recover, sweep
from bootstrap.rooms import get_room_service
from bootstrap.users import get_user_service
from domains.rooms.application.coordinator import RoomCoordinator
from domains.rooms.application.maintenance import inspect_room
from domains.rooms.application.presence import CONNECT_SECONDS, RoomPresence
from domains.rooms.domain.errors import RoomVersionConflictError
from domains.users.domain.errors import UserInRoomError
from main import app

ROOMS = "/api/v1/rooms"


@pytest.fixture
def client(engine):
    with TestClient(app, base_url="https://game.test", raise_server_exceptions=False) as client:
        client.post("/api/v1/users")
        yield client


def create(client):
    return client.post(ROOMS, json={"name": "별관"}).json()["data"]["id"]


def first_sql(request):
    payload = json.loads(request.content)
    statement = payload["batch"][0] if "batch" in payload else payload
    return statement["sql"].strip()


def lose_response(monkeypatch, statement, *, fail_read=False):
    send = httpx.Client.send
    writes = []
    failed = []

    def intercept(request, **kwargs):
        sql = first_sql(request)
        if fail_read and writes and not failed and sql.startswith("SELECT") and "FROM rooms" in sql:
            failed.append(sql)
            raise httpx.ReadTimeout("확인 조회 실패", request=request)
        result = send(request, **kwargs)
        if sql.startswith(statement):
            writes.append(sql)
            if len(writes) == 1:
                raise httpx.ReadTimeout("커밋 후 응답 유실", request=request)
        return result

    monkeypatch.setattr(httpx.Client, "send", staticmethod(intercept))
    return writes


@pytest.mark.parametrize("operation", ["create", "join", "leave"])
@pytest.mark.parametrize("engine", ["d1"], indirect=True)
def test_d1_confirm_lost_write_without_repeating_it(client, engine, monkeypatch, operation):
    presence = client.app_state["presence"]
    if operation == "create":
        writes = lose_response(monkeypatch, "INSERT INTO rooms")
        room_id = create(client)
        assert presence.get((room_id, 10000000)).deadline is not None
    else:
        room_id = create(client)
        if operation == "join":
            client.post("/api/v1/users")
        writes = lose_response(monkeypatch, "UPDATE rooms")
        assert client.post(f"{ROOMS}/{room_id}/{operation}").status_code == 204
        if operation == "join":
            assert presence.get((room_id, 10000001)).deadline is not None
        else:
            assert presence.get((room_id, 10000000)) is None
    assert len(writes) == 1


@pytest.mark.parametrize("engine", ["d1"], indirect=True)
def test_reconnect_before_sweep_notifies_host_of_unconfirmed_join(client, engine, monkeypatch):
    monkeypatch.setattr("bootstrap.presence.sweep", lambda _: None)
    room_id = create(client)
    presence = client.app_state["presence"]
    events = []
    presence.attach((room_id, 10000000), lambda: events.append(room_id))

    client.post("/api/v1/users")
    lose_response(monkeypatch, "UPDATE rooms", fail_read=True)
    assert client.post(f"{ROOMS}/{room_id}/join").status_code == 500

    key = room_id, 10000001
    with Session(engine) as session:
        coordinator = RoomCoordinator(get_room_service(session), presence)
        assert coordinator.attach(key, lambda: None)

    sweep(presence)
    sweep(presence)
    assert events == [room_id]
    assert key not in presence.pending
    assert presence.get(key).deadline is None


@pytest.mark.parametrize("engine", ["d1"], indirect=True)
def test_d1_unconfirmed_join_expires_even_if_first_check_failed(client, engine, monkeypatch):
    now = 0
    presence = client.app_state["presence"]
    presence.clock = lambda: now
    room_id = create(client)
    presence.attach((room_id, 10000000), lambda: None)
    client.post("/api/v1/users")
    lose_response(monkeypatch, "UPDATE rooms", fail_read=True)
    assert client.post(f"{ROOMS}/{room_id}/join").status_code == 500
    now += CONNECT_SECONDS + 1
    sweep(presence)
    with Session(engine) as session:
        assert get_room_service(session).find_by_id(room_id).members == (10000000,)


def test_restart_deadline_is_shared_even_before_recovery(client, engine):
    room_id = create(client)
    now = 0
    presence = RoomPresence(lambda: now)
    now = CONNECT_SECONDS + 5
    with Session(engine) as session:
        coordinator = RoomCoordinator(get_room_service(session), presence)
        assert not coordinator.attach((room_id, 10000000), lambda: None)
        coordinator.recover()
        assert presence.expired((room_id, 10000000))
        fresh = coordinator.create("신규", 10000000, None)
        assert presence.get((fresh.id, 10000000)).deadline == now + CONNECT_SECONDS
    sweep(presence)
    assert client.get(f"{ROOMS}/{room_id}").status_code == 404


@pytest.mark.parametrize("missing", ["absent", "deleted"])
def test_missing_profile_blocks_entry_and_recovery(client, engine, missing, orphan_member):
    bad = create(client)
    good = create(client)
    client.post("/api/v1/users")
    with Session(engine) as session:
        if missing == "deleted":
            users = get_user_service(session)
            users.delete(users.create_guest().id)
    orphan_member(bad, 10000002)
    assert [room["id"] for room in client.get(ROOMS).json()["data"]] == [good]
    assert client.post(f"{ROOMS}/{bad}/join").status_code == 404
    assert client.post(f"{ROOMS}/quick-join").json()["data"] == good
    restarted = RoomPresence()
    recover(restarted)
    assert bad in restarted.quarantined
    assert good not in restarted.quarantined


@pytest.mark.parametrize("problem", ["invalid", "missing"])
def test_only_unrecoverable_room_can_be_archived(client, engine, problem, orphan_member):
    room_id = create(client)
    with Session(engine) as session:
        rooms = get_room_service(session)
        users = get_user_service(session)
        assert inspect_room(rooms, room_id, archive_version=1).reason is None
        if problem == "invalid":
            session.execute(text("UPDATE room_members SET is_ready=1"))
        else:
            orphan_member(room_id, 10000009)
        session.commit()

        recover(client.app_state["presence"])
        assert client.post(f"{ROOMS}/{room_id}/leave").status_code == 404
        with pytest.raises(UserInRoomError):
            users.delete(10000000)
        inspected = inspect_room(rooms, room_id)
        assert inspected.reason and inspected.version == 1
        with pytest.raises(RoomVersionConflictError):
            inspect_room(rooms, room_id, archive_version=2)
        assert inspect_room(rooms, room_id, archive_version=1) == inspected
        users.delete(10000000)
        assert users.find_by_id(10000000) is None
        row = session.execute(text("SELECT version, deleted_at FROM rooms")).one()
        assert row.version == 2 and row.deleted_at
        assert session.scalar(text("SELECT 1 FROM room_members WHERE user_id = 10000000"))


@pytest.mark.parametrize("engine", ["d1"], indirect=True)
def test_late_commit_after_empty_read_is_detected(client, engine, monkeypatch):
    room_id = create(client)
    client.post("/api/v1/users")
    presence = client.app_state["presence"]
    original = httpx.Client.send
    delayed = []

    def intercept(request, **kwargs):
        if first_sql(request).startswith("UPDATE rooms"):
            delayed.append((request, kwargs))
            raise httpx.ReadTimeout("응답 시간 초과", request=request)
        return original(request, **kwargs)

    monkeypatch.setattr(httpx.Client, "send", staticmethod(intercept))
    assert client.post(f"{ROOMS}/{room_id}/join").status_code == 500
    key = room_id, 10000001
    deadline = presence.pending[key].deadline
    request, kwargs = delayed.pop()
    original(request, **kwargs)
    sweep(presence)
    assert key not in presence.pending
    assert presence.get(key).deadline == deadline


@pytest.mark.parametrize("engine", ["d1"], indirect=True)
@pytest.mark.parametrize("operation", ["ready", "configure", "start"])
@pytest.mark.parametrize("fail_read", [False, True])
def test_lost_update_notifies_once(client, engine, monkeypatch, operation, fail_read):
    room_id = create(client)
    url = f"{ROOMS}/{room_id}"
    host = client.cookies["guest_session"]
    client.post("/api/v1/users")
    assert client.post(f"{url}/join").status_code == 204
    if operation == "start":
        assert client.put(f"{url}/ready", json={"ready": True}).status_code == 204
    if operation != "ready":
        client.cookies.clear()
        client.cookies.set("guest_session", host)

    presence = client.app_state["presence"]
    events = []
    presence.attach((room_id, 10000000), lambda: events.append(room_id))
    writes = lose_response(monkeypatch, "UPDATE rooms", fail_read=fail_read)
    if operation == "ready":
        response = client.put(f"{url}/ready", json={"ready": True})
    elif operation == "configure":
        response = client.patch(url, json={"name": "신관", "password": "1234"})
    else:
        response = client.post(f"{url}/start")

    assert response.status_code == (500 if fail_read else 204)
    sweep(presence)
    sweep(presence)
    assert events == [room_id]
    assert len(writes) == 1


@pytest.mark.parametrize("engine", ["d1"], indirect=True)
def test_late_update_refreshes_open_socket(client, engine, monkeypatch):
    room_id = create(client)
    url = f"{ROOMS}/{room_id}"
    presence = client.app_state["presence"]
    send = httpx.Client.send
    delayed = []

    def intercept(request, **kwargs):
        if first_sql(request).startswith("UPDATE rooms"):
            delayed.append(request)
            raise httpx.ReadTimeout("저장 지연", request=request)
        return send(request, **kwargs)

    with client.websocket_connect(
        f"wss://game.test{url}/ws", headers={"origin": "https://game.test"},
    ) as socket:
        assert socket.receive_text() == "ping"
        socket.send_text("pong")
        assert socket.receive_json()["data"]["name"] == "별관"
        monkeypatch.setattr(httpx.Client, "send", staticmethod(intercept))
        assert client.patch(url, json={"name": "신관"}).status_code == 500
        assert room_id in presence.pending_updates
        assert len(delayed) == 1
        send(delayed[0])
        sweep(presence)
        assert room_id not in presence.pending_updates
        assert socket.receive_json()["data"]["name"] == "신관"
