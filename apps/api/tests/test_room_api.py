import json
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from bootstrap.presence import run_work
from domains.rooms.application.coordinator import RoomCoordinator
from domains.rooms.infrastructure.sql_repository import SQLRoomRepository
from domains.users.infrastructure.sql_repository import SQLUserRepository
from main import app

ROOMS = "/api/v1/rooms"


@pytest.fixture
def players(engine):
    with (
        TestClient(app, base_url="https://game.test") as host,
        TestClient(app, base_url="https://game.test") as guest,
    ):
        for client in (host, guest):
            assert client.post("/api/v1/users").status_code == 201
        yield host, guest


def assert_error(response, status, code):
    assert response.status_code == status
    assert response.json()["error"]["code"] == code


def test_room_lifecycle(players):
    host, guest = players
    owner = host.get("/api/v1/users/me").json()["data"]
    visitor = guest.get("/api/v1/users/me").json()["data"]
    created = host.post(ROOMS, json={"name": " 별관 ", "password": "달빛"})
    assert created.status_code == 201
    room = created.json()["data"]
    assert room == {
        "id": room["id"], "name": "별관", "status": "waiting", "is_private": True, "game": None,
        "members": [{**owner, "is_host": True, "ready": False}],
    }

    url = f"{ROOMS}/{room['id']}"
    assert_error(guest.get(url), 409, "ROOM_NOT_MEMBER")
    assert host.patch(url, json={"name": "본관"}).status_code == 204
    assert_error(guest.post(f"{url}/join"), 422, "ROOM_INVALID_PASSWORD")
    assert guest.post(f"{url}/join", json={"password": "달빛"}).status_code == 204
    assert_error(guest.patch(url, json={"password": None}), 409, "ROOM_HOST_REQUIRED")
    assert_error(guest.post(f"{url}/start"), 409, "ROOM_HOST_REQUIRED")
    assert_error(host.put(f"{url}/ready", json={"ready": True}), 409, "ROOM_GUEST_REQUIRED")

    for ready in (True, False, True):
        assert guest.put(f"{url}/ready", json={"ready": ready}).status_code == 204
        detail = host.get(url)
        assert detail.headers["cache-control"] == "no-store"
        assert detail.json()["data"] == {
            **room, "name": "본관",
            "members": [*room["members"], {**visitor, "is_host": False, "ready": ready}],
        }
        if not ready:
            assert_error(host.post(f"{url}/start"), 409, "ROOM_NOT_READY")

    assert host.post(f"{url}/start").status_code == 204
    assert host.get(ROOMS).json()["data"] == []
    listed = host.get(ROOMS, params={"include_playing": True}).json()["data"]
    assert [(item["id"], item["status"]) for item in listed] == [(room["id"], "playing")]
    assert host.post(f"{ROOMS}/quick-join").status_code == 404
    playing = guest.get(url).json()["data"]
    assert playing["status"] == "playing"
    assert not any(member["ready"] for member in playing["members"])
    assert_error(host.post(f"{url}/start"), 409, "ROOM_NOT_WAITING")
    assert guest.post(f"{url}/leave").status_code == 204
    assert host.get(url).json()["data"]["status"] == "finished"
    assert host.post(f"{url}/leave").status_code == 204
    assert_error(host.get(url), 404, "ROOM_NOT_FOUND")


def test_password_and_host_changes(players):
    host, guest = players
    room = host.post(ROOMS, json={"name": "별관"}).json()["data"]
    url = f"{ROOMS}/{room['id']}"
    assert host.patch(url, json={"password": "별빛"}).status_code == 204
    assert_error(guest.post(f"{url}/join", json={"password": "달빛"}), 422, "ROOM_INVALID_PASSWORD")
    assert host.patch(url, json={"password": None}).status_code == 204
    assert guest.post(f"{url}/join").status_code == 204
    assert guest.put(f"{url}/ready", json={"ready": True}).status_code == 204
    assert host.post(f"{url}/leave").status_code == 204

    detail = guest.get(url).json()["data"]
    assert detail["is_private"] is False
    assert detail["name"] == "별관"
    assert detail["members"] == [
        {**guest.get("/api/v1/users/me").json()["data"], "is_host": True, "ready": False}
    ]


def test_authentication_and_input_validation(players):
    host, guest = players
    assert_error(host.post(ROOMS, json={"name": " "}), 422, "ROOM_INVALID_NAME")
    assert_error(host.post(ROOMS, json={"name": "방", "host_id": 1}), 422, "INVALID_REQUEST")
    assert_error(host.patch(f"{ROOMS}/missing", json={}), 422, "INVALID_REQUEST")
    assert_error(host.put(f"{ROOMS}/missing/ready", json={"ready": "false"}), 422, "INVALID_REQUEST")
    assert_error(host.post(f"{ROOMS}/missing/join"), 404, "ROOM_NOT_FOUND")

    guest.cookies.clear()
    assert_error(guest.post(ROOMS, json={"name": "방"}), 401, "USER_SESSION_REQUIRED")
    assert_error(guest.get(f"{ROOMS}/missing"), 401, "USER_SESSION_REQUIRED")


def test_settings_validation_and_combined_update(players):
    host, _ = players
    room = host.post(ROOMS, json={"name": "별관"}).json()["data"]
    url = f"{ROOMS}/{room['id']}"
    for body, field in [
        ({"name": 123}, "name"),
        ({"name": None, "password": "달빛"}, "name"),
        ({"password": False}, "password"),
    ]:
        response = host.patch(url, json=body)
        assert_error(response, 422, "INVALID_REQUEST")
        assert response.json()["error"]["fields"] == [f"body.{field}"]

    assert host.patch(url, json={"name": "본관", "password": "달빛"}).status_code == 204
    assert host.get(url).json()["data"] == {**room, "name": "본관", "is_private": True}


def test_join_limits_and_conflict(players, monkeypatch):
    host, guest = players
    room = host.post(ROOMS, json={"name": "별관"}).json()["data"]
    url = f"{ROOMS}/{room['id']}"
    with monkeypatch.context() as patch:
        patch.setattr(SQLRoomRepository, "update", lambda self, record: False)
        assert_error(guest.post(f"{url}/join"), 409, "ROOM_VERSION_CONFLICT")

    assert guest.post(f"{url}/join").status_code == 204
    assert_error(guest.post(f"{url}/join"), 409, "ROOM_ALREADY_JOINED")
    assert guest.put(f"{url}/ready", json={"ready": True}).status_code == 204
    with TestClient(app, base_url="https://game.test") as visitor:
        for _ in range(2):
            visitor.post("/api/v1/users")
            assert visitor.post(f"{url}/join").status_code == 204
            assert visitor.put(f"{url}/ready", json={"ready": True}).status_code == 204
        visitor.post("/api/v1/users")
        assert_error(visitor.post(f"{url}/join"), 409, "ROOM_FULL")
        assert host.post(f"{url}/start").status_code == 204
        assert_error(visitor.post(f"{url}/join"), 409, "ROOM_NOT_WAITING")


def test_room_detail_batches_profiles_in_join_order(players, monkeypatch):
    host, guest = players
    room = host.post(ROOMS, json={"name": "별관"}).json()["data"]
    url = f"{ROOMS}/{room['id']}"
    with TestClient(app, base_url="https://game.test") as other:
        other_profile = other.post("/api/v1/users").json()["data"]
        assert other.post(f"{url}/join").status_code == 204
    assert guest.post(f"{url}/join").status_code == 204

    calls = []
    find_by_ids = SQLUserRepository.find_by_ids

    def record_lookup(repository, ids):
        calls.append(ids)
        return find_by_ids(repository, ids)

    monkeypatch.setattr(SQLUserRepository, "find_by_ids", record_lookup)
    members = host.get(url).json()["data"]["members"]
    assert calls == [(10000002, 10000001)]
    assert members[1]["public_id"] == other_profile["public_id"]


def test_word_chain_full_match(players, engine):
    host, guest = players
    room_id = host.post(ROOMS, json={"name": "한 판"}).json()["data"]["id"]
    url = f"{ROOMS}/{room_id}"
    assert guest.post(f"{url}/join").status_code == 204
    assert guest.put(f"{url}/ready", json={"ready": True}).status_code == 204
    assert host.post(f"{url}/start").status_code == 204

    game = host.get(url).json()["data"]["game"]
    words = "사과 과자 자동차 차표 표범 범인 인사 사자 자전거 거미 미술 술잔 잔디 디저트 트럭 럭비".split()
    for turn, word in enumerate(words):
        body = {"match_id": game["match_id"], "turn": turn, "word": word, "request_id": str(turn)}
        if turn == 0:
            assert guest.post(f"{url}/words", json=body).status_code == 409
            assert host.post(f"{url}/words", json={**body, "word": ""}).status_code == 422
        assert players[turn % 2].post(f"{url}/words", json=body).status_code == 204
        if turn == 0:
            assert host.post(f"{url}/words", json=body).status_code == 204
            assert host.post(f"{url}/words", json={**body, "request_id": "stale"}).status_code == 409

    # 마지막 단어의 응답이 유실되어도 재전송은 성공하고 새 요청은 거절한다.
    assert guest.post(f"{url}/words", json=body).status_code == 204
    assert guest.post(f"{url}/words", json={**body, "request_id": "late"}).status_code == 409
    result = guest.get(url).json()["data"]
    assert result["status"] == "finished"
    state = result["game"]["state"]
    assert state["words"] == words and state["round"] == 8
    assert state["current"] is None and state["deadline"] is None
    assert [p["rank"] for p in state["players"]] == [1, 1]
    assert len({p["role"] for p in state["players"]}) == 2
    assert all(p["score"] == 80 for p in state["players"])
    rematch = {"match_id": game["match_id"]}
    assert guest.post(f"{url}/rematch", json=rematch).status_code == 409
    assert host.post(f"{url}/rematch", json={"match_id": "old"}).status_code == 409
    assert host.post(f"{url}/leave").status_code == 204
    assert guest.get(url).json()["data"]["game"]["state"]["players"][1]["member"] == 0

    assert guest.post(f"{url}/rematch", json=rematch).status_code == 204
    waiting = guest.get(url).json()["data"]
    assert waiting["status"] == "waiting" and waiting["game"] is None
    assert host.post(f"{url}/join").status_code == 204
    assert guest.post(f"{url}/start").status_code == 409
    assert host.put(f"{url}/ready", json={"ready": True}).status_code == 204
    assert guest.post(f"{url}/start").status_code == 204
    new_game = host.get(url).json()["data"]["game"]
    assert new_game["match_id"] != game["match_id"]
    assert new_game["state"]["words"] == []
    assert all(p["score"] == 0 for p in new_game["state"]["players"])
    assert guest.post(f"{url}/rematch", json=rematch).status_code == 409
    assert guest.post(f"{url}/words", json=body).status_code == 409

    with engine.connect() as db:
        assert db.execute(text("SELECT id FROM game_matches")).all() == [(game["match_id"],)]

    assert host.post(f"{url}/leave").status_code == 204
    assert guest.post(f"{url}/leave").status_code == 204
    with engine.connect() as db:
        assert db.execute(text("""
            SELECT match_id, game_state, match_started_at FROM rooms WHERE status = 'closed'
        """)).one() == (None, None, None)
        first, second = db.execute(text("""
            SELECT id, end_reason, results FROM game_matches
            WHERE room_id = :room AND game_type = 'word_chain' AND started_at <= finished_at
            ORDER BY rowid
        """), {"room": room_id}).all()
        assert (first.id, first.end_reason) == (game["match_id"], "completed")
        assert json.loads(first.results) == [
            {"role": p["role"], "score": 80, "rank": 1} for p in state["players"]
        ]
        assert (second.id, second.end_reason) == (new_game["match_id"], "early_exit")
        assert json.loads(second.results) == [
            {"role": new_game["state"]["players"][0]["role"], "score": 0, "rank": 1},
            {"role": new_game["state"]["players"][1]["role"], "score": 0, "rank": None},
        ]


@pytest.mark.parametrize(("change", "status"), [({"word": "가"}, 422), ({"match_id": "old"}, 409)])
def test_invalid_word_request_does_not_change_turn(players, change, status):
    host, guest = players
    room_id = host.post(ROOMS, json={"name": "판정"}).json()["data"]["id"]
    url = f"{ROOMS}/{room_id}"
    assert guest.post(f"{url}/join").status_code == 204
    assert guest.put(f"{url}/ready", json={"ready": True}).status_code == 204
    assert host.post(f"{url}/start").status_code == 204
    game = host.get(url).json()["data"]["game"]
    body = {"match_id": game["match_id"], "turn": 0, "word": "사과", "request_id": "first"}
    assert host.post(f"{url}/words", json={**body, **change}).status_code == status
    state = host.get(url).json()["data"]["game"]["state"]
    assert state["turn"] == 0 and state["players"][0]["score"] == 0
    assert state["deadline"] == game["state"]["deadline"]
    assert host.post(f"{url}/words", json=body).status_code == 204


@pytest.mark.parametrize(("offset", "word", "status", "score"), [
    (-0.001, "사과", 204, 1),
    (-0.001, "과뫄뫄", 204, -15),
    (0, "사과", 409, -10),
])
def test_deadline_waits_for_received_submission(players, monkeypatch, offset, word, status, score):
    host, guest = players
    room_id = host.post(ROOMS, json={"name": "마감 직전"}).json()["data"]["id"]
    url = f"{ROOMS}/{room_id}"
    assert guest.post(f"{url}/join").status_code == 204
    assert guest.put(f"{url}/ready", json={"ready": True}).status_code == 204
    assert host.post(f"{url}/start").status_code == 204

    presence = host.app_state["presence"]
    deadline = next(job for job in presence.schedule(room_id) if job.kind == "game")
    # 앞선 작업이 지연돼 단어를 판정할 때는 원래 마감에서 10초가 지난 상황이다.
    processed_at = deadline.game_deadline + 10
    body = {"match_id": deadline.match_id, "turn": 0, "word": word, "request_id": "first"}
    submitted, closing = Event(), Event()
    update = RoomCoordinator._update

    def clock():
        if submitted.is_set():
            closing.set()
            return processed_at
        return deadline.game_deadline + offset

    def pause_before_room_lock(self, *args, **kwargs):
        # 입력은 접수됐지만 아직 잠금을 얻지 못한 시점에 마감 작업을 시작한다.
        submitted.set()
        assert closing.wait(3)
        return update(self, *args, **kwargs)

    monkeypatch.setattr("domains.rooms.application.coordinator.time", clock)
    monkeypatch.setattr("domains.word_chain.rules.time", lambda: processed_at)
    monkeypatch.setattr("domains.rooms.application.query.time", lambda: processed_at)
    monkeypatch.setattr(RoomCoordinator, "_update", pause_before_room_lock)
    with ThreadPoolExecutor(max_workers=1) as pool:
        response = pool.submit(host.post, f"{url}/words", json=body)
        assert submitted.wait(3)
        run_work(presence, room_id, deadline)
        assert response.result(timeout=3).status_code == status

    state = host.get(url).json()["data"]["game"]["state"]
    assert state["turn"] == 1
    assert state["players"][0]["score"] == score
    assert state["words"] == (["사과"] if score > 0 else [])
    assert state["remaining_ms"] == 10000
    current = next(job for job in presence.schedule(room_id) if job.kind == "game")
    assert current.game_deadline == state["deadline"] == processed_at + 10


@pytest.mark.parametrize("inactive", [False, True])
def test_word_submission_checks_account_in_cached_write(players, engine, monkeypatch, inactive):
    from bootstrap.connections import snapshot

    host, guest = players
    room_id = host.post(ROOMS, json={"name": "활성 계정"}).json()["data"]["id"]
    url = f"{ROOMS}/{room_id}"
    assert guest.post(f"{url}/join").status_code == 204
    assert guest.put(f"{url}/ready", json={"ready": True}).status_code == 204
    assert host.post(f"{url}/start").status_code == 204

    presence = host.app_state["presence"]
    key = room_id, 10000000

    def token():
        pass

    presence.attach(key, token)
    match = snapshot(presence, key, token).game.match_id
    if inactive:
        with engine.begin() as db:
            db.execute(text("UPDATE users SET deleted_at=CURRENT_TIMESTAMP WHERE id=10000000"))
    else:
        def fail_read(*args):
            pytest.fail("정상 제출은 갱신 조건에서 계정을 검사해야 한다.")

        monkeypatch.setattr(SQLUserRepository, "find_by_id", fail_read)

    body = {"match_id": match, "turn": 0, "word": "사과", "request_id": "first"}
    response = host.post(f"{url}/words", json=body)
    if inactive:
        assert_error(response, 401, "USER_SESSION_REQUIRED")
    else:
        assert response.status_code == 204
    with engine.connect() as db:
        assert db.scalar(text("SELECT json_extract(game_state, '$.state.turn') FROM rooms")) == int(not inactive)


def test_word_route_keeps_schema_auth_and_method_checks(engine):
    path = ROOMS + "/{room_id}/words"
    route = app.openapi()["paths"][path]
    assert set(route) == {"post"}
    assert set(route["post"]["responses"]) == {"204", "401", "404", "409", "422", "500"}
    assert str(app.url_path_for("submit_word", room_id="room")) == f"{ROOMS}/room/words"

    body = {"match_id": "m", "turn": 0, "word": "사과", "request_id": "first"}
    with TestClient(app) as client:
        url = path.format(room_id="room")
        assert_error(client.get(url), 405, "METHOD_NOT_ALLOWED")
        assert_error(client.post(url, json=body), 401, "USER_SESSION_REQUIRED")
