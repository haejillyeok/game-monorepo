import asyncio
import json
from contextlib import contextmanager

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from room_work import sweep

from bootstrap.presence import recover
from bootstrap.room_tasks import RoomTaskManager
from bootstrap.rooms import get_room_service
from bootstrap.users import get_user_service
from domains.rooms.application.coordinator import RoomCoordinator
from domains.rooms.application.maintenance import inspect_room
from domains.rooms.application.presence import CONNECT_SECONDS, RoomPresence
from domains.rooms.application.recovery import PendingMembership, PendingUpdate
from domains.rooms.domain.errors import RoomVersionConflictError
from domains.users.domain.errors import UserInRoomError
from domains.word_chain.rules import SubmitWord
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
    monkeypatch.setattr("domains.rooms.application.presence.RETRY_SECONDS", 60)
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
        expected = coordinator.prepare_connection(key)
        assert expected is not None
        assert presence.confirm_connection(key, expected, lambda: None)

    sweep(presence, room_id)
    sweep(presence, room_id)
    assert events == [room_id]
    assert presence.recovery.pending_membership(key) is None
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
    sweep(presence, room_id)
    with Session(engine) as session:
        assert get_room_service(session).find_by_id(room_id).members == (10000000,)


def test_restart_deadline_is_shared_even_before_recovery(client, engine):
    room_id = create(client)
    now = 0
    presence = RoomPresence(lambda: now)
    now = CONNECT_SECONDS + 5
    with Session(engine) as session:
        coordinator = RoomCoordinator(get_room_service(session), presence)
        assert coordinator.prepare_connection((room_id, 10000000)) is None
        coordinator.recover()
        assert presence.expired((room_id, 10000000))
        fresh = coordinator.create("신규", 10000000, None)
        assert presence.get((fresh.id, 10000000)).deadline == now + CONNECT_SECONDS
    sweep(presence, room_id)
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
    assert restarted.is_quarantined(bad)
    assert not restarted.is_quarantined(good)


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
    deadline = presence.recovery.pending_membership(key).deadline
    request, kwargs = delayed.pop()
    original(request, **kwargs)
    sweep(presence, room_id)
    assert presence.recovery.pending_membership(key) is None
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
    sweep(presence, room_id)
    sweep(presence, room_id)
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
        assert presence.recovery.pending_update(room_id) is not None
        assert len(delayed) == 1
        send(delayed[0])
        sweep(presence, room_id)
        assert presence.recovery.pending_update(room_id) is None
        assert socket.receive_json()["data"]["name"] == "신관"


@pytest.mark.parametrize("engine", ["d1"], indirect=True)
@pytest.mark.parametrize("late_commit", [True, False])
def test_expiry_waits_for_original_write_result(client, engine, monkeypatch, late_commit):
    room_id = create(client)
    original = httpx.Client.send
    writes = []

    def delay(request, **kwargs):
        if first_sql(request).startswith("UPDATE rooms"):
            writes.append((request, kwargs))
            if len(writes) == 1:
                raise httpx.ReadTimeout("저장 결과 미확인", request=request)
        return original(request, **kwargs)

    monkeypatch.setattr(httpx.Client, "send", staticmethod(delay))

    async def scenario():
        now = 100
        manager = RoomTaskManager()
        presence = manager.presence
        presence.clock = lambda: now
        key = room_id, 10000000

        async def wait_for_retry(at):
            async with asyncio.timeout(2):
                while True:
                    task = manager.task_for(room_id)
                    if task and any(
                        work.kind == "membership" and task.schedule.scheduled_at(work) == at
                        for work in presence.schedule(room_id) or ()
                    ):
                        return
                    await asyncio.sleep(0.005)

        try:
            presence.expect(key, deadline=now)
            await wait_for_retry(101)
            deadline = presence.recovery.pending_membership(key).deadline
            now += 1
            manager.wake(room_id)
            await wait_for_retry(102)
            assert len(writes) == 1
            assert presence.recovery.pending_membership(key).deadline == deadline

            with Session(engine) as session:
                coordinator = RoomCoordinator(get_room_service(session), presence)
                with pytest.raises(RoomVersionConflictError):
                    coordinator.leave(*key)
            assert len(writes) == 1

            if late_commit:
                request, kwargs = writes[0]
                original(request, **kwargs)
                now += 1
            else:
                now = deadline
            manager.wake(room_id)
            async with asyncio.timeout(2):
                while room_id in manager.active_rooms():
                    await asyncio.sleep(0.005)
            assert len(writes) == (1 if late_commit else 2)
            assert presence.schedule(room_id) is None
        finally:
            await manager.close()

    asyncio.run(scenario())


def test_expiry_snapshot_is_invalid_after_reconnect(client, engine):
    room_id = create(client)
    key = room_id, 10000000
    presence = RoomPresence()
    presence.expect(key, deadline=0)
    expiry, = presence.schedule(room_id)
    def token():
        pass

    presence.attach(key, token)

    with Session(engine) as session:
        service = get_room_service(session)
        RoomCoordinator(service, presence).process_work(room_id, expiry)
        assert service.find_by_id(room_id).members == (key[1],)
    assert presence.connected(key, token)


@pytest.mark.parametrize("operation", ["membership", "update"])
def test_read_started_before_deadline_cannot_confirm_missing_write(client, engine, monkeypatch, operation):
    room_id = create(client)
    now = 119.9
    presence = RoomPresence(lambda: now)
    key = room_id, 10000000
    presence.expect(key, 90)
    if operation == "membership":
        presence.recovery.mark_pending(key, PendingMembership(False, 120))
    else:
        presence.recovery.register_update(room_id, PendingUpdate(1, 120))

    with Session(engine) as session:
        service = get_room_service(session)
        coordinator = RoomCoordinator(service, presence)
        read = service.repository.find_by_id

        def delayed_read(room_id):
            nonlocal now
            result = read(room_id)
            now = 121
            return result

        monkeypatch.setattr(service.repository, "find_by_id", delayed_read)
        job = presence.schedule(room_id)[0]
        coordinator.process_work(room_id, job)
        assert job in presence.schedule(room_id)
        coordinator.process_work(room_id, job)
        assert job not in presence.schedule(room_id)


@pytest.mark.parametrize("engine", ["d1"], indirect=True)
def test_quick_join_skips_uncertain_expiry_but_not_uncertain_join(client, monkeypatch, engine):
    first, second = create(client), create(client)
    client.post("/api/v1/users")
    presence = client.app_state["presence"]
    original = httpx.Client.send
    writes = []

    def intercept(request, **kwargs):
        if first_sql(request).startswith("UPDATE rooms"):
            writes.append(request)
            if len(writes) == 1:
                raise httpx.ReadTimeout("퇴장 응답 유실", request=request)
        return original(request, **kwargs)

    monkeypatch.setattr(httpx.Client, "send", staticmethod(intercept))
    with presence.lock(first):
        presence.get((first, 10000000)).deadline = 0
    response = client.post(f"{ROOMS}/quick-join")
    assert response.json()["data"] == second
    assert len(writes) == 2
    assert not presence.recovery.pending_membership((first, 10000000)).entering

    create(client)
    client.post("/api/v1/users")
    writes.clear()
    response = client.post(f"{ROOMS}/quick-join")
    assert response.status_code == 500
    assert len(writes) == 1
    assert presence.recovery.pending_membership((second, 10000002)).entering


@pytest.mark.parametrize("engine", ["d1"], indirect=True)
@pytest.mark.parametrize("committed", [True, False])
@pytest.mark.parametrize("fail_read", [True, False])
def test_quick_retry_waits_for_previous_join(client, engine, monkeypatch, committed, fail_read):
    presence = client.app_state["presence"]
    now = 0
    presence.clock = lambda: now
    first, second = create(client), create(client)
    # 입장 결과를 확인하는 동안 두 후보의 방장은 접속을 유지한다.
    for room_id in (first, second):
        with presence.lock(room_id):
            presence.attach((room_id, 10000000), lambda: None)
    client.post("/api/v1/users")

    original = httpx.Client.send
    writes = []
    failed = []

    def intercept(request, **kwargs):
        if first_sql(request).startswith("UPDATE rooms"):
            writes.append((request, kwargs))
            if len(writes) == 1:
                raise httpx.ReadTimeout("입장 결과 미확인", request=request)
        if fail_read and writes and first_sql(request).startswith("SELECT") and not failed:
            failed.append(request)
            raise httpx.ReadTimeout("입장 확인 조회 실패", request=request)
        return original(request, **kwargs)

    monkeypatch.setattr(httpx.Client, "send", staticmethod(intercept))
    quick = f"{ROOMS}/quick-join"
    assert client.post(quick).status_code == 500
    assert bool(failed) == fail_read
    assert client.post(quick).status_code == 409
    assert len(writes) == 1
    if committed:
        request, kwargs = writes[0]
        assert original(request, **kwargs).json()["written"]
    else:
        now += CONNECT_SECONDS
    sweep(presence, first)

    assert client.post(quick).json()["data"] == first
    assert len(writes) == (1 if committed else 2)
    assert not has_joined(client, second)

    if committed:
        with client.websocket_connect(f"wss://game.test{ROOMS}/{first}/ws",
                                      headers={"origin": "https://game.test"}) as socket:
            assert socket.receive_text() == "ping"
            assert client.post(quick).json()["data"] == second


def has_joined(client, room_id):
    return next(r["joined"] for r in client.get(ROOMS).json()["data"] if r["id"] == room_id)


@pytest.mark.parametrize("engine", ["d1"], indirect=True)
def test_quick_join_skips_failed_expiry_confirmation(client, engine, monkeypatch):
    first, second = create(client), create(client)
    client.post("/api/v1/users")
    presence = client.app_state["presence"]
    original = httpx.Client.send
    failures = []

    def intercept(request, **kwargs):
        sql = first_sql(request)
        if not failures and sql.startswith("UPDATE rooms"):
            failures.append("write")
            raise httpx.ReadTimeout("퇴장 결과 미확인", request=request)
        if failures == ["write"] and sql.startswith("SELECT") and "FROM rooms" in sql:
            failures.append("read")
            raise httpx.ReadTimeout("확인 조회 실패", request=request)
        return original(request, **kwargs)

    monkeypatch.setattr(httpx.Client, "send", staticmethod(intercept))
    with presence.lock(first):
        presence.get((first, 10000000)).deadline = 0
    response = client.post(f"{ROOMS}/quick-join")
    assert failures == ["write", "read"]
    assert response.status_code == 200
    assert response.json()["data"] == second
    assert not presence.recovery.pending_membership((first, 10000000)).entering


def test_quarantine_releases_only_affected_pending_joins():
    presence = RoomPresence()
    recovery = presence.recovery
    recovery.mark_pending(("one", 1), PendingMembership(True, 100))
    recovery.mark_pending(("two", 1), PendingMembership(True, 100))
    with presence.lock("one"):
        presence.quarantine("one")
    with pytest.raises(RoomVersionConflictError):
        with recovery.quick_join(1):
            pytest.fail("다른 객실에 미확인 입장이 남아 있습니다.")
    with presence.lock("two"):
        presence.quarantine("two")
    with recovery.quick_join(1) as previous:
        assert previous is None


@pytest.mark.parametrize("engine", ["d1"], indirect=True)
def test_quick_join_remembers_immediately_confirmed_lost_write(client, engine, monkeypatch):
    first, second = create(client), create(client)
    client.post("/api/v1/users")
    writes = lose_response(monkeypatch, "UPDATE rooms")
    for _ in range(2):
        assert client.post(f"{ROOMS}/quick-join").json()["data"] == first
    assert len(writes) == 1
    assert not has_joined(client, second)


def test_recovery_page_cannot_overwrite_a_newer_turn(engine, monkeypatch):
    with Session(engine) as db:
        users = get_user_service(db)
        host, guest = users.create_guest().id, users.create_guest().id
        rooms = get_room_service(db)
        presence = RoomPresence()
        coordinator = RoomCoordinator(rooms, presence)
        room = coordinator.create("복구 중 제출", host, None)
        coordinator.join(room.id, guest, None)
        coordinator.set_ready(room.id, guest, True)
        coordinator.start(room.id, host)
        first = next(job for job in presence.schedule(room.id) if job.kind == "game")
        monkeypatch.setattr("domains.word_chain.rules.time", lambda: first.game_deadline - 5)
        original_lock = presence.lock

        @contextmanager
        def submit_before_lock(room_id):
            # 목록을 읽은 직후, 복구 작업이 잠금을 얻기 전에 다음 턴을 저장한다.
            monkeypatch.setattr(presence, "lock", original_lock)
            action = SubmitWord(first.match_id, host, first.game_deadline - 5, "a", 0, "사과")
            coordinator.apply_action(room_id, action)
            with original_lock(room_id):
                yield

        monkeypatch.setattr(presence, "lock", submit_before_lock)
        coordinator.recover()
        current = next(job for job in presence.schedule(room.id) if job.kind == "game")
        assert current.game_deadline == first.game_deadline + 5
        coordinator.process_work(room.id, first)
        monkeypatch.setattr("domains.rooms.application.coordinator.time", lambda: current.game_deadline)
        coordinator.process_work(room.id, current)
        restored = rooms.find_by_id(room.id).session.state
        assert restored.turn == 2 and restored.scores == (5, -10)


def test_update_recheck_quarantines_only_corrupt_room(engine, monkeypatch):
    with Session(engine) as db:
        users = get_user_service(db)
        host, guest = users.create_guest().id, users.create_guest().id
        rooms = get_room_service(db)
        presence = RoomPresence()
        coordinator = RoomCoordinator(rooms, presence)
        broken, other = [coordinator.create(name, host, None).id for name in ("손상", "정상")]
        for room_id in (broken, other):
            coordinator.join(room_id, guest)
            coordinator.set_ready(room_id, guest, True)
            coordinator.start(room_id, host)

        notifications = []
        presence.attach((broken, host), lambda: notifications.append(broken))
        with db.begin():
            version = rooms.repository.find_by_id(broken).version
            db.execute(text("UPDATE rooms SET version=version+1, game_state='{' WHERE id=:id"), {"id": broken})
        presence.recovery.register_update(broken, PendingUpdate(version, presence.clock() + 20))
        update = next(job for job in presence.schedule(broken) if job.kind == "update")
        coordinator.process_work(broken, update)

        assert presence.excluded_rooms() == {broken}
        assert presence.get((broken, host)) is None
        assert presence.recovery.pending_update(broken) is None
        assert presence.schedule(broken) is None
        assert notifications == [broken]

        deadline = next(job for job in presence.schedule(other) if job.kind == "game")
        monkeypatch.setattr("domains.rooms.application.coordinator.time", lambda: deadline.game_deadline)
        coordinator.process_work(other, deadline)
        assert rooms.find_by_id(other).session.state.turn == 1


def test_transient_update_recheck_failure_remains_scheduled(engine, monkeypatch):
    with Session(engine) as db:
        rooms = get_room_service(db)
        presence = RoomPresence()
        coordinator = RoomCoordinator(rooms, presence)
        presence.recovery.register_update("room", PendingUpdate(1, presence.clock() + 20))
        job, = presence.schedule("room")

        def unavailable(room_id):
            raise TimeoutError()

        with monkeypatch.context() as patch:
            patch.setattr(rooms.repository, "find_by_id", unavailable)
            with pytest.raises(TimeoutError):
                coordinator.process_work("room", job)
        assert not presence.is_quarantined("room")
        assert presence.schedule("room") == (job,)
        coordinator.process_work("room", job)
        assert presence.schedule("room") is None


def test_timeout_grants_full_turn_after_slow_read(engine, monkeypatch):
    with Session(engine) as db:
        users = get_user_service(db)
        host, guest = users.create_guest().id, users.create_guest().id
        rooms = get_room_service(db)
        presence = RoomPresence()
        coordinator = RoomCoordinator(rooms, presence)
        room_id = coordinator.create("마감 조회 지연", host, None).id
        coordinator.join(room_id, guest)
        coordinator.set_ready(room_id, guest, True)
        coordinator.start(room_id, host)

        deadline = next(job for job in presence.schedule(room_id) if job.kind == "game")
        now = deadline.game_deadline
        read = rooms.repository.find_by_id

        def slow_read(room_id):
            nonlocal now
            now += 4
            return read(room_id)

        monkeypatch.setattr("domains.rooms.application.coordinator.time", lambda: now)
        monkeypatch.setattr("domains.word_chain.rules.time", lambda: now)
        with monkeypatch.context() as delay:
            delay.setattr(rooms.repository, "find_by_id", slow_read)
            coordinator.process_work(room_id, deadline)

        state = rooms.find_by_id(room_id).session.state
        scheduled = next(job for job in presence.schedule(room_id) if job.kind == "game")
        assert state.turn == 1 and state.scores == (-10, 0)
        assert scheduled.game_deadline == state.next_deadline == now + 10


def test_quick_join_retry_quarantines_corrupt_result_and_finds_another_room(engine):
    with Session(engine) as db:
        users = get_user_service(db)
        host, guest = users.create_guest().id, users.create_guest().id
        presence = RoomPresence()
        coordinator = RoomCoordinator(get_room_service(db), presence)
        broken = coordinator.create("손상", host, None).id
        assert coordinator.quick_join(guest) == broken
        other = coordinator.create("정상", host, None).id

        with db.begin():
            db.execute(text("UPDATE rooms SET game_type='unknown' WHERE id=:id"), {"id": broken})

        assert coordinator.quick_join(guest) == other
        assert presence.excluded_rooms() == {broken}
        assert presence.get((broken, guest)) is None
        assert not presence.recovery.has_result((broken, guest))
        assert presence.recovery.has_result((other, guest))
