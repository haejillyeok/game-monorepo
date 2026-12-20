import time
from threading import Event

import jwt
import pytest
from fastapi import WebSocketDisconnect
from fastapi.testclient import TestClient

from room_work import sweep

from bootstrap.presence import recover
from bootstrap.users import get_guest_tokens, request_tokens
from domains.rooms.application.presence import CONNECT_SECONDS, RECONNECT_SECONDS, RoomPresence
from main import app

ORIGIN = "https://game.test"
ROOMS = "/api/v1/rooms"


@pytest.fixture
def client(engine):
    with TestClient(app, base_url=ORIGIN) as client:
        assert client.post("/api/v1/users").status_code == 201
        yield client


def create(client, name="별관", password=None):
    return client.post(ROOMS, json={"name": name, "password": password}).json()["data"]["id"]


def connect(client, room_id, origin=ORIGIN):
    return client.websocket_connect(
        f"wss://game.test{ROOMS}/{room_id}/ws", headers={"origin": origin}
    )


def test_disconnect_reconnect_and_multiple_tabs(client):
    room_id = create(client)
    key = room_id, 10000000
    presence = client.app_state["presence"]
    now = time.monotonic()
    presence.clock = lambda: now
    with connect(client, room_id) as first:
        assert first.receive_text() == "ping"
        first.send_text("pong")
        with connect(client, room_id) as second:
            assert second.receive_text() == "ping"
        now += CONNECT_SECONDS + 1
        sweep(presence, room_id)
        assert client.get(f"{ROOMS}/{room_id}").status_code == 200

    assert presence.get(key).deadline == now + RECONNECT_SECONDS
    now += RECONNECT_SECONDS - 1
    with connect(client, room_id) as socket:
        assert socket.receive_text() == "ping"
        now += 2
        sweep(presence, room_id)
        assert client.get(f"{ROOMS}/{room_id}").status_code == 200
    now += RECONNECT_SECONDS
    sweep(presence, room_id)
    assert client.get(f"{ROOMS}/{room_id}").status_code == 404
    assert client.get("/api/v1/users/me").status_code == 200


def test_socket_auth_and_origin(client):
    room_id = create(client)
    with pytest.raises(WebSocketDisconnect), connect(client, room_id, "https://another.test"):
        pytest.fail()
    with pytest.raises(WebSocketDisconnect), connect(client, "missing"):
        pytest.fail()
    client.post("/api/v1/users")
    with pytest.raises(WebSocketDisconnect), connect(client, room_id):
        pytest.fail()
    client.cookies.clear()
    with pytest.raises(WebSocketDisconnect), connect(client, room_id):
        pytest.fail()


def test_server_restart_and_unconnected_players(client):
    room_id = create(client)
    now = 0
    restarted = RoomPresence(lambda: now)
    recover(restarted)
    sweep(restarted, room_id)
    now += CONNECT_SECONDS
    sweep(restarted, room_id)
    assert client.get(f"{ROOMS}/{room_id}").status_code == 404


def test_search_and_quick_join(client):
    create(client, "비밀", "달빛")
    room_id = create(client, "서쪽 별관")
    assert client.post(f"{ROOMS}/quick-join").status_code == 404
    client.post("/api/v1/users")
    for term in ("별관", room_id[:8]):
        assert client.get(ROOMS, params={"q": term}).json()["data"] == [{
            "id": room_id, "name": "서쪽 별관", "member_count": 1, "is_private": False, "joined": False,
            "status": "waiting",
        }]
    assert client.post(f"{ROOMS}/quick-join").json()["data"] == room_id
    assert client.post(f"{ROOMS}/quick-join").json()["data"] == room_id
    assert client.get(f"{ROOMS}/{room_id}").status_code == 200


def test_expired_host_transfers_room_and_old_socket_cannot_remove_rejoin(client):
    room_id = create(client)
    presence = client.app_state["presence"]
    now = time.monotonic()
    presence.clock = lambda: now
    client.post("/api/v1/users")
    url = f"{ROOMS}/{room_id}"
    client.post(f"{url}/join")
    client.put(f"{url}/ready", json={"ready": True})
    with connect(client, room_id) as old:
        assert old.receive_text() == "ping"
        assert client.post(f"{url}/leave").status_code == 204
        assert client.post(f"{url}/join").status_code == 204
        client.put(f"{url}/ready", json={"ready": True})
    with connect(client, room_id) as current:
        assert current.receive_text() == "ping"
        now += CONNECT_SECONDS + 1
        sweep(presence, room_id)
        members = client.get(url).json()["data"]["members"]
        assert len(members) == 1
        assert members[0]["is_host"] and not members[0]["ready"]


def test_heartbeat_timeout_and_automatic_departure(client, monkeypatch):
    monkeypatch.setattr("domains.rooms.presentation.socket.PONG_TIMEOUT", 0.05)
    monkeypatch.setattr("domains.rooms.application.presence.RECONNECT_SECONDS", 0)
    room_id = create(client)
    with connect(client, room_id) as socket:
        assert socket.receive_text() == "ping"
        with pytest.raises(WebSocketDisconnect) as closed:
            socket.receive_text()
        assert closed.value.code == 1001

    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        if client.get(f"{ROOMS}/{room_id}").status_code == 404:
            return
        time.sleep(0.1)
    pytest.fail("연결이 만료된 객실이 닫히지 않았습니다.")


def test_local_websocket_cookie_and_origin(engine):
    with TestClient(app, base_url="http://127.0.0.1:8000") as local:
        local.post("/api/v1/users")
        room_id = create(local)
        with local.websocket_connect(
            f"ws://127.0.0.1:8000{ROOMS}/{room_id}/ws",
            headers={"origin": "http://localhost:3000"},
        ) as socket:
            assert socket.receive_text() == "ping"
            socket.send_text("pong")


def test_expired_player_ends_game_and_cannot_rejoin(client):
    room_id = create(client)
    url = f"{ROOMS}/{room_id}"
    host_cookie = client.cookies["guest_session"]
    client.post("/api/v1/users")
    guest_cookie = client.cookies["guest_session"]
    assert client.post(f"{url}/join").status_code == 204
    assert client.put(f"{url}/ready", json={"ready": True}).status_code == 204

    client.cookies.clear()
    client.cookies.set("guest_session", host_cookie)
    assert client.post(f"{url}/start").status_code == 204
    assert client.get(ROOMS).json()["data"] == []
    presence = client.app_state["presence"]
    with connect(client, room_id) as host:
        assert host.receive_text() == "ping"
        presence.clock = lambda: time.monotonic() + CONNECT_SECONDS + 1
        sweep(presence, room_id)
        assert client.get(url).json()["data"]["status"] == "finished"

    client.cookies.clear()
    client.cookies.set("guest_session", guest_cookie)
    assert client.post(f"{url}/join").json()["error"]["code"] == "ROOM_NOT_WAITING"
    with pytest.raises(WebSocketDisconnect), connect(client, room_id):
        pytest.fail()


def test_jwt_expiration_closes_socket_and_starts_grace(client, monkeypatch):
    room_id = create(client)
    expires = get_guest_tokens().verify(client.cookies["guest_session"]).expires_at
    monkeypatch.setattr("bootstrap.auth.time", lambda: expires - 0.2)
    with connect(client, room_id) as socket:
        assert socket.receive_text() == "ping"
        socket.send_text("pong")
        assert socket.receive_json()["type"] == "room.snapshot"
        with pytest.raises(WebSocketDisconnect) as closed:
            socket.receive_text()
        assert closed.value.code == 1008

    state = client.app_state["presence"].get((room_id, 10000000))
    assert not state.sockets
    assert state.deadline is not None


def test_invalid_cookie_denied_for_both_protocols(client):
    room_id = create(client)
    for cookie in ("invalid", jwt.encode(
        {"sub": "10000000", "iat": 1, "exp": 2}, "a" * 32, algorithm="HS256"
    )):
        client.cookies.clear()
        client.cookies.set("guest_session", cookie)
        assert client.get(ROOMS).status_code == 401
        with pytest.raises(WebSocketDisconnect), connect(client, room_id):
            pytest.fail()


def test_guest_verified_once_per_request_and_connection(client, monkeypatch):
    room_id = create(client)
    tokens = get_guest_tokens()
    verify = tokens.verify
    calls = []

    def count_verify(cookie):
        calls.append(1)
        return verify(cookie)

    monkeypatch.setattr(tokens, "verify", count_verify)
    monkeypatch.setitem(app.dependency_overrides, request_tokens, lambda: tokens)
    assert client.get("/api/v1/users/me").status_code == 200
    assert client.get(ROOMS).status_code == 200
    with connect(client, room_id) as socket:
        assert socket.receive_text() == "ping"
        socket.send_text("pong")
    assert len(calls) == 3


def initial_snapshot(socket):
    assert socket.receive_text() == "ping"
    socket.send_text("pong")
    return socket.receive_json()


def test_room_socket_follows_asyncapi(client):
    spec = client.get("/api/asyncapi.json").json()
    channel = spec["channels"]["room"]
    messages = channel["messages"]
    schemas = spec["components"]["schemas"]
    http = client.get("/api/openapi.json").json()["components"]["schemas"]
    assert schemas["RoomDetail"] == http["RoomDetail"]
    assert schemas["RoomSnapshot"]["properties"]["data"] == {"$ref": "#/components/schemas/RoomDetail"}

    room_id = create(client)
    path = channel["address"].format(room_id=room_id)
    with client.websocket_connect(f"wss://game.test{path}", headers={"origin": ORIGIN}) as socket:
        assert socket.receive_text() == messages["ping"]["payload"]["const"]
        socket.send_text(messages["pong"]["payload"]["const"])
        assert socket.receive_json() == {
            "type": schemas["RoomSnapshot"]["properties"]["type"]["const"],
            "data": client.get(f"{ROOMS}/{room_id}").json()["data"],
        }


def test_room_sync_across_members_and_tabs(client, monkeypatch):
    room_id = create(client)
    url = f"{ROOMS}/{room_id}"
    host_cookie = client.cookies["guest_session"]

    def expected():
        return {"type": "room.snapshot", "data": client.get(url).json()["data"]}

    with connect(client, room_id) as host:
        assert initial_snapshot(host) == expected()
        client.post("/api/v1/users")
        assert client.post(f"{ROOMS}/quick-join").json()["data"] == room_id
        assert host.receive_json() == expected()

        with connect(client, room_id) as guest, connect(client, room_id) as tab:
            assert initial_snapshot(guest) == initial_snapshot(tab) == expected()
            assert client.put(f"{url}/ready", json={"ready": True}).status_code == 204
            assert host.receive_json() == guest.receive_json() == tab.receive_json() == expected()

            client.cookies.clear()
            client.cookies.set("guest_session", host_cookie)
            assert client.patch(url, json={"name": "신관", "password": "1234"}).status_code == 204
            assert host.receive_json() == guest.receive_json() == tab.receive_json() == expected()
            now = time.time()
            monkeypatch.setattr("domains.rooms.application.query.time", lambda: now)
            monkeypatch.setattr("domains.word_chain.rules.time", lambda: now)
            assert client.post(f"{url}/start").status_code == 204
            first = host.receive_json()
            assert first == guest.receive_json() == tab.receive_json() == expected()
            assert first["data"]["game"]["state"]["remaining_ms"] == 10000

            now += 4
            with connect(client, room_id) as reconnected:
                current = initial_snapshot(reconnected)
                assert current == expected()
                assert current["data"]["game"]["state"]["remaining_ms"] == 6000

            assert client.post(f"{url}/leave").status_code == 204
            with pytest.raises(WebSocketDisconnect) as closed:
                host.receive_json()
            assert closed.value.code == 1000
            final = guest.receive_json()
            assert tab.receive_json() == final
            assert final["data"]["status"] == "finished"
            assert final["data"]["members"][0]["is_host"]


def test_snapshot_after_expiry_and_reconnect(client):
    room_id = create(client)
    url = f"{ROOMS}/{room_id}"
    presence = client.app_state["presence"]
    client.post("/api/v1/users")
    assert client.post(f"{url}/join").status_code == 204
    with connect(client, room_id) as guest:
        assert len(initial_snapshot(guest)["data"]["members"]) == 2
        presence.clock = lambda: time.monotonic() + CONNECT_SECONDS + 1
        sweep(presence, room_id)
        update = guest.receive_json()
        assert update["data"]["members"][0]["is_host"]
        assert len(update["data"]["members"]) == 1

    with connect(client, room_id) as reconnected:
        assert initial_snapshot(reconnected) == update


def test_leave_before_first_pong_closes_every_tab(client, monkeypatch):
    monkeypatch.setattr("domains.rooms.presentation.socket.PONG_TIMEOUT", 1)
    room_id = create(client)
    with connect(client, room_id) as first, connect(client, room_id) as second:
        assert first.receive_text() == second.receive_text() == "ping"
        assert client.post(f"{ROOMS}/{room_id}/leave").status_code == 204
        for tab in (first, second):
            with pytest.raises(WebSocketDisconnect) as closed:
                tab.receive_text()
            assert closed.value.code == 1000


def test_one_profile_query_per_change_across_tabs_and_users(client, monkeypatch):
    from domains.users.application.service import UserService

    room_id = create(client)
    url = f"{ROOMS}/{room_id}"
    other = create(client)
    cookie = client.cookies["guest_session"]
    queries = []
    find = UserService.find_by_ids

    def count(self, ids):
        queries.append(ids)
        return find(self, ids)

    with connect(client, other) as isolated, connect(client, room_id) as host:
        initial_snapshot(isolated)
        initial_snapshot(host)
        client.post("/api/v1/users")
        assert client.post(f"{url}/join").status_code == 204
        host.receive_json()
        with connect(client, room_id) as guest, connect(client, room_id) as tab:
            initial_snapshot(guest)
            initial_snapshot(tab)
            monkeypatch.setattr(UserService, "find_by_ids", count)
            assert client.put(f"{url}/ready", json={"ready": True}).status_code == 204
            update = host.receive_json()
            assert update == guest.receive_json() == tab.receive_json()
            assert update["data"]["members"][1]["ready"]
            assert len(queries) == 1
            client.cookies.clear()
            client.cookies.set("guest_session", cookie)
            assert client.patch(f"{ROOMS}/{other}", json={"name": "별채"}).status_code == 204
            isolated_update = isolated.receive_json()
            assert isolated_update["data"]["id"] == other
            assert isolated_update["data"]["name"] == "별채"


def test_change_during_snapshot_delivery_is_not_lost(client, monkeypatch):
    from domains.rooms.presentation import socket

    room_id = create(client)
    url = f"{ROOMS}/{room_id}"
    loaded, resume = Event(), Event()
    snapshot = socket.snapshot

    def pause_first(*args):
        detail = snapshot(*args)
        loaded.set()
        assert resume.wait(3)
        return detail

    monkeypatch.setattr(socket, "snapshot", pause_first)
    with connect(client, room_id) as host:
        assert host.receive_text() == "ping"
        host.send_text("pong")
        try:
            assert loaded.wait(3)
            assert client.patch(url, json={"name": "새 이름"}).status_code == 204
        finally:
            resume.set()
        assert host.receive_json()["data"]["name"] == "별관"
        assert host.receive_json()["data"]["name"] == "새 이름"


def test_snapshot_failure_closes_and_allows_reconnect(client, monkeypatch):
    room_id = create(client)

    def unavailable(*args):
        raise RuntimeError("조회 실패")

    with monkeypatch.context() as patch:
        patch.setattr("domains.rooms.presentation.socket.snapshot", unavailable)
        with connect(client, room_id) as host:
            with pytest.raises(WebSocketDisconnect) as closed:
                initial_snapshot(host)
            assert closed.value.code == 1011

    with connect(client, room_id) as host:
        assert initial_snapshot(host)["data"]["id"] == room_id


def test_room_task_expires_without_requests(client):
    room_id = create(client)
    presence = client.app_state["presence"]
    key = room_id, 10000000
    with presence.lock(room_id):
        presence.expect(key, presence.clock() + 0.03)

    limit = time.monotonic() + 2
    while presence.tracked(room_id) and time.monotonic() < limit:
        time.sleep(0.01)
    assert not presence.tracked(room_id)
    assert client.get(f"{ROOMS}/{room_id}").status_code == 404


def test_quick_join_reuses_first_success_until_socket_connects(client):
    first, second = create(client), create(client)
    client.post("/api/v1/users")
    quick = f"{ROOMS}/quick-join"
    assert client.post(quick).json()["data"] == first
    presence = client.app_state["presence"]
    key = first, 10000001
    deadline = presence.get(key).deadline
    assert client.post(quick).json()["data"] == first
    assert presence.get(key).deadline == deadline
    assert presence.get((second, key[1])) is None
    with connect(client, first) as socket:
        initial_snapshot(socket)
        assert client.post(quick).json()["data"] == second


def test_game_views_are_private_across_http_sockets_and_tabs(client, monkeypatch):
    from test_game_contracts import CounterRules
    from domains.games.registry import GameRegistry

    monkeypatch.setattr("bootstrap.rooms.GAMES", GameRegistry(CounterRules()))
    room_id = create(client)
    url = f"{ROOMS}/{room_id}"
    host_cookie = client.cookies["guest_session"]
    assert client.get(url).json()["data"]["game"] is None
    with connect(client, room_id) as host:
        initial_snapshot(host)
        client.post("/api/v1/users")
        guest_cookie = client.cookies["guest_session"]
        client.post(f"{url}/join")
        host.receive_json()
        with connect(client, room_id) as guest, connect(client, room_id) as guest_tab:
            initial_snapshot(guest)
            initial_snapshot(guest_tab)
            client.cookies.clear()
            client.cookies.set("guest_session", host_cookie)
            assert client.post(f"{url}/start").status_code == 204
            east = host.receive_json()["data"]
            west = guest.receive_json()["data"]
            assert guest_tab.receive_json()["data"] == west
            assert client.get(url).json()["data"] == east
            client.cookies.clear()
            client.cookies.set("guest_session", guest_cookie)
            assert client.get(url).json()["data"] == west
            assert east["game"]["match_id"] == west["game"]["match_id"]
            assert east["game"]["state"] == {"count": 0, "seat": "east"}
            assert west["game"]["state"] == {"count": 0, "seat": "west"}
            assert set(west["game"]) == {"match_id", "game_type", "state"}
            assert "private-data" not in str(east) + str(west)


def test_guest_view_failure_only_closes_guest_socket(client, monkeypatch):
    from test_game_contracts import CounterRules, CounterState
    from domains.games.registry import GameRegistry

    def project(state, user_id):
        if user_id == 10000001:
            raise ValueError("손님 정보 생성 실패")
        return {"count": state.count}

    monkeypatch.setattr("bootstrap.rooms.GAMES", GameRegistry(CounterRules()))
    monkeypatch.setattr(CounterState, "view", project)
    room_id = create(client)
    url = f"{ROOMS}/{room_id}"
    owner = client.cookies["guest_session"]
    client.post("/api/v1/users")
    assert client.post(f"{url}/join").status_code == 204
    with connect(client, room_id) as guest:
        initial_snapshot(guest)
        client.cookies.clear()
        client.cookies.set("guest_session", owner)
        with connect(client, room_id) as host:
            initial_snapshot(host)
            assert client.post(f"{url}/start").status_code == 204
            with pytest.raises(WebSocketDisconnect) as closed:
                guest.receive_json()
            assert closed.value.code == 1011
            assert host.receive_json()["data"]["game"]["state"] == {"count": 0}
            assert client.get(url).json()["data"]["game"]["state"] == {"count": 0}


def send_chat(socket, text, request_id=1):
    socket.send_json({"type": "chat.send", "request_id": request_id, "text": text})
    events = [socket.receive_json(), socket.receive_json()]
    events.sort(key=lambda event: event["type"])
    assert events[0] == {"type": "chat.result", "request_id": request_id, "code": "OK"}
    assert events[1]["type"] == "room.chat"
    return events[1]


def test_waiting_chat(client):
    room_id = create(client)
    url = f"{ROOMS}/{room_id}"
    host_cookie = client.cookies["guest_session"]
    with connect(client, room_id) as host:
        initial_snapshot(host)
        client.post("/api/v1/users")
        assert client.post(f"{url}/join").status_code == 204
        sender = host.receive_json()["data"]["members"][-1]["public_id"]
        with connect(client, room_id) as guest, connect(client, room_id) as tab:
            initial_snapshot(guest)
            initial_snapshot(tab)
            for invalid in ({"text": " "}, {"text": "가" * 301}, {"text": "a", "public_id": "b"}):
                guest.send_json({"type": "chat.send", "request_id": 7, **invalid})
                assert guest.receive_json() == {
                    "type": "chat.result", "request_id": 7, "code": "INVALID_REQUEST",
                }
            for index, text in enumerate(("안녕", "가" * 300, "아 시발 진짜"), 1):
                event = send_chat(guest, f" {text} ", index)
                assert host.receive_json() == tab.receive_json() == event
                assert event["data"] == {"public_id": sender, "text": text.replace("시발", "***")}

            assert client.put(f"{url}/ready", json={"ready": True}).status_code == 204
            assert host.receive_json()["type"] == "room.snapshot"
            client.cookies.clear()
            client.cookies.set("guest_session", host_cookie)
            assert client.post(f"{url}/start").status_code == 204
            assert host.receive_json()["data"]["status"] == "playing"
            host.send_json({"type": "chat.send", "request_id": 5, "text": "게임"})
            assert host.receive_json()["code"] == "ROOM_NOT_WAITING"


def test_chat_isolated_and_not_replayed(client):
    first = create(client)
    with connect(client, first) as host:
        initial_snapshot(host)
        client.post("/api/v1/users")
        second = create(client)
        with connect(client, second) as other:
            initial_snapshot(other)
            assert send_chat(other, "다른 방")["data"]["text"] == "다른 방"
        with connect(client, second) as new:
            initial_snapshot(new)
            assert send_chat(new, "새 연결")["data"]["text"] == "새 연결"
        assert client.post(f"{ROOMS}/{first}/join").status_code == 204
        assert host.receive_json()["type"] == "room.snapshot"


def test_chat_rate_limit_shared_across_tabs(client):
    room_id = create(client)
    presence = client.app_state["presence"]
    now = presence.clock()
    presence.clock = lambda: now
    with connect(client, room_id) as first, connect(client, room_id) as second:
        initial_snapshot(first)
        initial_snapshot(second)
        for index in range(1, 6):
            assert send_chat(first, "안녕", index) == second.receive_json()
        second.send_json({"type": "chat.send", "request_id": 6, "text": "안녕"})
        assert second.receive_json()["code"] == "RATE_LIMITED"
        now += 3
        assert send_chat(second, "다시", 7) == first.receive_json()


@pytest.mark.parametrize("before_start", [0, 5])
def test_chat_after_start_always_reports_room_status(client, before_start):
    room_id = create(client)
    url = f"{ROOMS}/{room_id}"
    host = client.cookies["guest_session"]
    client.post("/api/v1/users")
    assert client.post(f"{url}/join").status_code == 204
    assert client.put(f"{url}/ready", json={"ready": True}).status_code == 204
    client.cookies.clear()
    client.cookies.set("guest_session", host)

    presence = client.app_state["presence"]
    now = presence.clock()
    presence.clock = lambda: now
    with connect(client, room_id) as socket:
        initial_snapshot(socket)
        for index in range(before_start):
            send_chat(socket, "대기", index + 1)
        assert client.post(f"{url}/start").status_code == 204
        assert socket.receive_json()["data"]["status"] == "playing"
        for request_id in range(6, 12):
            socket.send_json({"type": "chat.send", "request_id": request_id, "text": "시작 후"})
            assert socket.receive_json()["code"] == "ROOM_NOT_WAITING"
        assert len(presence.get((room_id, 10000000)).chat_times) == before_start


def test_chat_does_not_replace_pong(client, monkeypatch):
    monkeypatch.setattr("domains.rooms.presentation.socket.PING_SECONDS", 0.1)
    monkeypatch.setattr("domains.rooms.presentation.socket.PONG_TIMEOUT", 0.3)
    with connect(client, create(client)) as socket:
        initial_snapshot(socket)
        assert socket.receive_text() == "ping"
        send_chat(socket, "안녕")
        with pytest.raises(WebSocketDisconnect) as closed:
            socket.receive_text()
        assert closed.value.code == 1001


def test_snapshot_notifications_are_grouped_by_event_loop():
    from domains.rooms.application.presence import RoomListener

    first, second, notified = [], [], []
    sockets = [
        RoomListener(lambda: notified.append(1), first.append),
        RoomListener(lambda: notified.append(2), first.append),
        RoomListener(lambda: notified.append(3), second.append),
    ]
    for token in sockets:
        token.snapshot_due = False
    RoomListener.notify_group(sockets)
    assert all(token.snapshot_due for token in sockets)
    assert len(first) == len(second) == 1
    first[0]()
    assert notified == [1, 2]
    second[0]()
    assert notified == [1, 2, 3]


def test_concurrent_sockets_share_one_cold_lookup(monkeypatch):
    import asyncio
    import json
    from types import SimpleNamespace
    from weakref import WeakValueDictionary

    from domains.rooms.application.presence import RoomListener, SnapshotEntry
    from domains.rooms.application.query import RoomDetail
    from domains.rooms.domain.room import RoomStatus
    from domains.rooms.presentation import socket

    presence = RoomPresence()
    state = SimpleNamespace(presence=presence, snapshot_locks=WeakValueDictionary())
    client_socket = SimpleNamespace(state=state)
    detail = RoomDetail("room", "대기실", RoomStatus.WAITING, False, [], None)
    calls = []
    release = Event()

    async def scenario():
        loop = asyncio.get_running_loop()
        started = asyncio.Event()
        tokens = [RoomListener(lambda: None, loop.call_soon_threadsafe) for _ in range(4)]
        keys = [("room", user) for user in range(1, 5)]
        for key, token in zip(keys, tokens, strict=True):
            presence.expect(key)
            assert presence.confirm_connection(key, presence.get(key), token)

        def snapshot(presence, key, token):
            calls.append(key)
            loop.call_soon_threadsafe(started.set)
            assert release.wait(3)
            with presence.lock("room"):
                presence.snapshots.store("room", SnapshotEntry((1, 2, 3, 4), detail, None))
            return detail

        monkeypatch.setattr(socket, "snapshot", snapshot)
        pending = asyncio.gather(*(socket.load_frame(client_socket, key, token)
                                   for key, token in zip(keys, tokens, strict=True)))
        try:
            await asyncio.wait_for(started.wait(), 2)
        finally:
            release.set()
        frames = await asyncio.wait_for(pending, 3)
        assert len(calls) == 1
        assert len(set(frames)) == 1 and json.loads(frames[0])["data"]["name"] == "대기실"

    asyncio.run(scenario())
