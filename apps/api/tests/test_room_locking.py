import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from pathlib import Path
from threading import Event
from weakref import ref

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from bootstrap.games import GAMES
from bootstrap.auth import active_user
from bootstrap.presence import recover
from bootstrap.rooms import get_room_service
from bootstrap.users import get_user_service
from domains.rooms.application.coordinator import RoomCoordinator
from domains.rooms.application.presence import GameEventQueue, RoomPresence
from domains.rooms.domain.errors import RoomVersionConflictError
from domains.rooms.domain.room import Room
from domains.rooms.infrastructure.sql_repository import SQLRoomRepository
from domains.users.domain import errors
from main import app

ROOMS = "/api/v1/rooms"


@pytest.fixture
def client(engine):
    with TestClient(app, base_url="https://game.test") as client:
        client.post("/api/v1/users")
        yield client


def create(client):
    return client.post(ROOMS, json={"name": "달빛"}).json()["data"]["id"]


def test_no_connection_held_when_waiting_for_room_lock(client, monkeypatch):
    sessions = []
    original = SQLRoomRepository.__init__
    presence = client.app_state["presence"]
    lock = presence.lock

    def capture(repository, session):
        sessions.append(session)
        original(repository, session)

    @contextmanager
    def checked(room_id):
        assert not sessions[-1].in_transaction()
        with lock(room_id):
            yield

    monkeypatch.setattr(SQLRoomRepository, "__init__", capture)
    monkeypatch.setattr(presence, "lock", checked)
    room_id = create(client)
    client.post("/api/v1/users")
    assert client.post(f"{ROOMS}/quick-join").json()["data"] == room_id
    recover(presence)


def test_locks_are_per_room_and_reclaimed():
    presence = RoomPresence()
    locks = [presence.lock(str(i)) for i in range(100)]
    assert len(set(locks)) == 100
    assert locks[0] is presence.lock("0")
    first = ref(locks[0])
    del locks
    assert first() is None


def test_game_events_wait_only_for_the_same_room_and_resume_after_failure():
    queue = GameEventQueue()
    registered = Event()
    now = 10

    def clock():
        registered.set()
        return now

    def receive(room_id):
        with queue.enter(room_id, clock) as received_at:
            return received_at

    with ThreadPoolExecutor(max_workers=2) as pool:
        with pytest.raises(ValueError, match="판정 실패"), queue.enter("first", lambda: 9):
            waiting = pool.submit(receive, "first")
            assert registered.wait(2)
            assert pool.submit(receive, "other").result(timeout=2) == 10
            assert not waiting.done()
            now = 11
            raise ValueError("판정 실패")

        assert waiting.result(timeout=2) == 10


def test_quick_join_prefers_oldest_room_with_expired_member(client):
    first = create(client)
    create(client)
    for _ in range(3):
        client.post("/api/v1/users")
        assert client.post(f"{ROOMS}/{first}/join").status_code == 204

    client.post("/api/v1/users")
    client.app_state["presence"].get((first, 10000001)).deadline = 0
    assert client.post(f"{ROOMS}/quick-join").json()["data"] == first


def test_corrupt_room_is_excluded_before_pagination(client, engine):
    empty, invalid, good = create(client), create(client), create(client)
    with Session(engine) as session:
        session.execute(text("DELETE FROM room_members WHERE room_id=:id"), {"id": empty})
        session.execute(text("UPDATE rooms SET password_hash='bad' WHERE id=:id"), {"id": invalid})
        session.commit()

    recover(client.app_state["presence"])
    assert [r["id"] for r in client.get(ROOMS + "?limit=1").json()["data"]] == [good]
    client.post("/api/v1/users")
    assert client.post(f"{ROOMS}/{empty}/join").status_code == 404
    assert client.post(f"{ROOMS}/quick-join").json()["data"] == good


def test_delete_requires_leaving_all_rooms(client, engine):
    first, second = create(client), create(client)
    with Session(engine) as session:
        users = get_user_service(session)
        for room_id in (first, second):
            with pytest.raises(errors.UserInRoomError):
                users.delete(10000000)
            assert client.post(f"{ROOMS}/{room_id}/leave").status_code == 204
        users.delete(10000000)
        users.delete(10000000)
    assert client.get(ROOMS).status_code == 401


def test_deleted_identity_cannot_be_stored_after_authentication(engine):
    with Session(engine) as session:
        users = get_user_service(session)
        host, guest = users.create_guest(), users.create_guest()
        rooms = get_room_service(session)
        room = Room("별관", host.id, game=GAMES.resolve())
        rooms.create(room)
        users.delete(guest.id)
        with pytest.raises(RoomVersionConflictError):
            rooms.join(room.id, guest.id)
        with pytest.raises(RoomVersionConflictError):
            rooms.create(Room("새 객실", guest.id, game=GAMES.resolve()))


def test_recovery_pages_and_releases_each_transaction(client, engine, monkeypatch):
    ids = [create(client) for _ in range(5)]
    presence = RoomPresence()
    monkeypatch.setattr("domains.rooms.application.recovery_service.RECOVERY_PAGE", 2)
    with Session(engine) as session:
        coordinator = RoomCoordinator(get_room_service(session), presence)
        coordinator.recover()
        assert not session.in_transaction()
    assert all(presence.get((room_id, 10000000)) for room_id in ids)


def test_caller_transaction_cannot_enter_room_lock(engine):
    with Session(engine) as session, session.begin():
        coordinator = RoomCoordinator(get_room_service(session), RoomPresence())
        with pytest.raises(RuntimeError, match="객실 잠금"):
            coordinator.start("a", 10000000)
        with pytest.raises(RuntimeError, match="객실 잠금"):
            coordinator.recover()
        with pytest.raises(RuntimeError, match="객실 잠금"):
            coordinator.quick_join(10000000)
        assert session.in_transaction()


def test_single_connection_pool_allows_http_and_socket_to_progress(tmp_path):
    migrations = Path(__file__).resolve().parents[3] / "db/migrations"
    engine = create_engine(
        f"sqlite:///{tmp_path / 'single.db'}", pool_size=1, max_overflow=0, pool_timeout=1,
    )
    presence = RoomPresence()
    locked, authenticated = Event(), Event()
    try:
        with closing(sqlite3.connect(tmp_path / "single.db")) as db:
            for script in sorted(migrations.glob("*.sql")):
                db.executescript(script.read_text())
        with Session(engine) as session:
            users = get_user_service(session)
            host = users.create_guest()
            coordinator = RoomCoordinator(get_room_service(session), presence)
            room = coordinator.create("별관", host.id, None)

            def socket_lookup():
                with Session(engine) as other, presence.lock(room.id):
                    locked.set()
                    assert authenticated.wait(3)
                    with other.begin():
                        return get_room_service(other).find_by_id(room.id).host_id

            with ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(socket_lookup)
                assert locked.wait(3)
                active_user(users, host.id)
                authenticated.set()
                coordinator.configure(room.id, host.id, "본관")
                assert future.result() == host.id
    finally:
        engine.dispose()


def test_missing_member_is_not_reported_as_version_conflict(client, engine, orphan_member):
    room_id = create(client)
    orphan_member(room_id, 10000001)
    response = client.get(f"{ROOMS}/{room_id}")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "ROOM_MEMBER_UNAVAILABLE"


def test_room_is_available_after_repair_and_recovery(client, engine):
    room_id = create(client)
    with Session(engine) as session:
        session.execute(text("UPDATE room_members SET is_ready=1"))
        session.commit()
        assert client.get(f"{ROOMS}/{room_id}").status_code == 404
        assert client.get(ROOMS).json()["data"] == []
        session.execute(text("UPDATE room_members SET is_ready=0"))
        session.commit()

    recover(client.app_state["presence"])
    assert client.get(f"{ROOMS}/{room_id}").status_code == 200


def test_overlapping_quick_join_is_rejected_before_candidate_lookup(client, engine, monkeypatch):
    first, second = create(client), create(client)
    client.post("/api/v1/users")
    presence = client.app_state["presence"]
    entered, release = Event(), Event()
    candidates = SQLRoomRepository.candidates

    def pause_first(repository, *args):
        if not entered.is_set():
            entered.set()
            assert release.wait(3)
        return candidates(repository, *args)

    def join():
        with Session(engine) as session:
            return RoomCoordinator(get_room_service(session), presence).quick_join(10000001)

    monkeypatch.setattr(SQLRoomRepository, "candidates", pause_first)
    with ThreadPoolExecutor(max_workers=2) as pool:
        pending = pool.submit(join)
        try:
            assert entered.wait(2)
            with pytest.raises(RoomVersionConflictError):
                pool.submit(join).result(timeout=2)
        finally:
            release.set()
        assert pending.result(timeout=2) == first
    assert join() == first
    with presence.lock(first):
        presence.attach((first, 10000001), lambda: None)
    assert join() == second


def test_socket_holds_original_lock_until_disconnect(monkeypatch):
    from domains.rooms.application.presence import RoomListener

    presence = RoomPresence()
    key = "room", 1
    presence.expect(key)
    token = RoomListener(lambda: None, lambda callback: callback())
    lock = presence.lock("room")
    weak = ref(lock)
    assert presence.confirm_connection(key, presence.get(key), token)
    assert token.room_lock is lock

    with monkeypatch.context() as patch:
        def unexpected_lookup(room_id):
            pytest.fail("연결 중 객실 잠금을 다시 조회했습니다.")

        patch.setattr(presence, "lock", unexpected_lookup)
        with lock:
            assert presence.cached_game_frame(key, token, lambda _: None) is None

    presence.detach(key, token)
    del token, lock
    assert weak() is None
