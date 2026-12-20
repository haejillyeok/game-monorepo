import asyncio
import json
from contextlib import contextmanager
from functools import partial
from time import time

import pytest
from anyio import CapacityLimiter
from sqlalchemy import text
from sqlalchemy.orm import Session

from bootstrap.rooms import get_room_service
from bootstrap.users import get_user_service
from bootstrap.words import WordSubmission
from domains.rooms.application.coordinator import RoomCoordinator
from domains.rooms.application.presence import RoomPresence
from domains.rooms.application.query import RoomQueryService
from domains.rooms.application.repository import RoomWriteUncertain
from domains.users.infrastructure.guest_tokens import GuestSession
from domains.word_chain.rules import SubmitWord
from storage.async_batch import AsyncBatch


@pytest.fixture
def active_game(engine):
    with playing_room(engine) as game:
        yield game


@contextmanager
def playing_room(engine):
    with Session(engine) as db:
        rooms = get_room_service(db)
        users = get_user_service(db)
        host, guest = (users.create_guest().id for _ in range(2))
        presence = RoomPresence()
        coordinator = RoomCoordinator(rooms, presence)
        room = coordinator.create("비동기 입력", host, None)
        coordinator.join(room.id, guest)
        coordinator.set_ready(room.id, guest, True)
        coordinator.start(room.id, host)

        def token():
            pass

        key = room.id, host
        presence.attach(key, token)
        match = RoomQueryService(rooms, users, presence).snapshot(key, token).game.match_id

        def action(now):
            return SubmitWord(match, host, now, "first", 0, "사과")

        yield coordinator, users, room.id, host, action


@pytest.mark.parametrize("engine", ["d1"], indirect=True)
def test_lost_last_word_reply_confirms_results_without_rewriting(engine, active_game, monkeypatch):
    coordinator, _, room_id, _, _ = active_game
    entry = coordinator.presence.snapshots.get(room_id)
    match = entry.session.match_id
    words = "사과 과자 자동차 차표 표범 범인 인사 사자 자전거 거미 미술 술잔 잔디 디저트 트럭 럭비".split()
    batch = AsyncBatch()
    post = batch.post
    sizes = []

    async def lose_last_reply(payload):
        sizes.append(len(payload["batch"]))
        reply = await post(payload)
        if len(sizes) == len(words):
            raise TimeoutError()
        return reply

    async def scenario():
        write = partial(coordinator.rooms.repository.update_game_async, database="database", batch=batch)
        limit = CapacityLimiter(1)
        for turn, word in enumerate(words):
            action = lambda now: SubmitWord(match, entry.members[turn % 2], now, str(turn), turn, word)
            assert await coordinator.apply_async_action(room_id, action, lambda: None, write, limit)

    monkeypatch.setattr(batch, "post", lose_last_reply)
    asyncio.run(scenario())
    assert sizes == [1] * 15 + [2]
    assert coordinator.presence.recovery.pending_update(room_id) is None
    with engine.connect() as db:
        match_id, results = db.execute(text("SELECT id, results FROM game_matches")).one()
        assert match_id == match
        assert [(p["score"], p["rank"]) for p in json.loads(results)] == [(80, 1), (80, 1)]


@pytest.mark.parametrize("engine", ["d1"], indirect=True)
def test_lost_batch_reply_restores_both_rooms_without_rewriting(engine, monkeypatch):
    batch = AsyncBatch()
    batch.supports_results = batch.shared_sql = True
    post = batch.post
    calls = []

    async def lose_reply(payload):
        calls.append(payload)
        await post(payload)
        raise TimeoutError()

    monkeypatch.setattr(batch, "post", lose_reply)

    async def scenario(games):
        recovery_limit = CapacityLimiter(1)

        async def submit(game):
            coordinator, _, room_id, _, action = game
            write = partial(coordinator.rooms.repository.update_game_async, database="database", batch=batch)
            return await coordinator.apply_async_action(room_id, action, lambda: None, write, recovery_limit)

        assert await asyncio.gather(*(submit(game) for game in games)) == [True, True]
        assert len(calls) == 1 and len(calls[0]["batch"]) == 2
        assert calls[0]["sharedSql"].lstrip().startswith("UPDATE rooms")
        assert not batch.shared_sql and not batch.supports_results

    with playing_room(engine) as first, playing_room(engine) as second:
        asyncio.run(scenario([first, second]))
        for coordinator, _, room_id, _, _ in (first, second):
            assert coordinator.presence.recovery.pending_update(room_id) is None
            assert coordinator.rooms.find_by_id(room_id).session.state.words == ("사과",)


@pytest.mark.parametrize("engine", ["d1"], indirect=True)
@pytest.mark.parametrize("lost", [False, True])
def test_cancelled_request_finishes_before_duplicate(engine, active_game, monkeypatch, lost):
    coordinator, users, room_id, host, action = active_game
    batch = AsyncBatch()
    send = batch.post
    calls = []

    async def scenario():
        started, release = asyncio.Event(), asyncio.Event()

        async def delayed(payload):
            calls.append(payload)
            result = await send(payload)
            started.set()
            await release.wait()
            if lost:
                raise TimeoutError()
            return result

        monkeypatch.setattr(batch, "post", delayed)
        submitter = WordSubmission(
            GuestSession(host, int(time()) + 60), coordinator, users,
            partial(coordinator.rooms.repository.update_game_async, database="database", batch=batch), CapacityLimiter(1),
        )
        first = asyncio.create_task(submitter.submit(room_id, action))
        await asyncio.wait_for(started.wait(), 2)
        first.cancel()
        second = asyncio.create_task(submitter.submit(room_id, action))
        await asyncio.sleep(0)
        assert not second.done()
        assert coordinator.presence.snapshots.get(room_id).session.state.turn == 0
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await first
        assert await asyncio.wait_for(second, 3)
        assert len(calls) == 1
        assert coordinator.presence.recovery.pending_update(room_id) is None
        assert coordinator.rooms.find_by_id(room_id).session.state.words == ("사과",)

    asyncio.run(scenario())


@pytest.mark.parametrize("engine", ["d1"], indirect=True)
def test_unknown_response_defers_writes(engine, active_game, monkeypatch):
    coordinator, users, room_id, host, action = active_game
    batch = AsyncBatch()

    async def malformed(payload):
        return {"written": 1}

    monkeypatch.setattr(batch, "post", malformed)

    async def unexpected_success():
        pytest.fail("저장이 확인되기 전에 성공 응답을 보냈습니다.")

    async def scenario():
        write = partial(coordinator.rooms.repository.update_game_async, database="database", batch=batch)
        submitter = WordSubmission(GuestSession(host, int(time()) + 60), coordinator, users, write, CapacityLimiter(1))
        with pytest.raises(RoomWriteUncertain):
            await submitter.submit(room_id, action, confirmed=unexpected_success)
        assert coordinator.presence.recovery.pending_update(room_id) is not None
        assert coordinator.presence.snapshots.get(room_id).session.state.turn == 0

    asyncio.run(scenario())


def test_individual_results_and_legacy_worker():
    async def scenario():
        batch = AsyncBatch()
        sql = text("UPDATE rooms SET version = version + 1 WHERE id = :id RETURNING 1")
        requests = []

        async def send(payload):
            requests.append(payload)
            if len(requests) == 1:
                return {"written": False}
            return {"results": [entry["params"][0] == "ok" for entry in payload["batch"]]}

        batch.post = send
        assert not await batch.execute("db", sql, {"id": "old"})
        assert not batch.supports_results
        assert await batch.execute("db", sql, {"id": "ok"})
        result = await asyncio.gather(*(
            batch.execute("db", sql, {"id": room}) for room in ["stale", "ok", "other"]
        ))
        assert result == [False, True, False]
        assert [len(r["batch"]) for r in requests] == [1, 1, 3]

    asyncio.run(scenario())


@pytest.mark.parametrize("response", [{"results": [True]}, {"written": True}, {"results": [1, True]}])
def test_missing_batch_results_cannot_confirm_any_room(response):
    from storage.batch import BatchUncertain

    async def scenario():
        batch = AsyncBatch()
        batch.supports_results = True

        async def send(payload):
            return response

        batch.post = send
        results = await asyncio.gather(*(
            batch.execute("db", text("SELECT :id"), {"id": i}) for i in range(2)
        ), return_exceptions=True)
        assert all(isinstance(error, BatchUncertain) for error in results)

    asyncio.run(scenario())


@pytest.mark.parametrize("engine", ["d1"], indirect=True)
def test_cancelled_d1_write_schedules_confirmation(engine, active_game):
    coordinator, _, room_id, _, action = active_game

    async def scenario():
        async def interrupted(previous, updated):
            raise asyncio.CancelledError()

        with pytest.raises(asyncio.CancelledError):
            await coordinator.apply_async_action(room_id, action, lambda: None, interrupted, CapacityLimiter(1))
        assert coordinator.presence.recovery.pending_update(room_id) is not None
        assert coordinator.presence.snapshots.get(room_id).session.state.turn == 0

    asyncio.run(scenario())


@pytest.mark.parametrize("engine", ["d1"], indirect=True)
def test_deadline_cannot_overtake_async_d1_commit(engine, active_game, monkeypatch):
    coordinator, _, room_id, _, action = active_game
    presence = coordinator.presence
    deadline = next(job for job in presence.schedule(room_id) if job.kind == "game")
    batch = AsyncBatch()
    send = batch.post

    async def scenario():
        loop = asyncio.get_running_loop()
        started, queued = asyncio.Event(), asyncio.Event()
        writes = []

        def late_clock():
            loop.call_soon_threadsafe(queued.set)
            return deadline.game_deadline + 1

        async def post(payload):
            writes.append(payload)
            started.set()
            monkeypatch.setattr("domains.rooms.application.coordinator.time", late_clock)
            await asyncio.wait_for(queued.wait(), 2)
            return await send(payload)

        monkeypatch.setattr(batch, "post", post)
        write = partial(coordinator.rooms.repository.update_game_async, database="database", batch=batch)
        submit = asyncio.create_task(coordinator.apply_async_action(
            room_id, action, lambda: None, write, CapacityLimiter(1),
        ))
        await asyncio.wait_for(started.wait(), 2)
        timeout = asyncio.to_thread(coordinator.process_work, room_id, deadline)
        saved, _ = await asyncio.wait_for(asyncio.gather(submit, timeout), 3)
        assert saved and len(writes) == 1
        assert coordinator.rooms.find_by_id(room_id).session.state.words == ("사과",)

    asyncio.run(scenario())


def test_queued_cancellation_does_not_let_timeout_skip_first_action():
    presence = RoomPresence()
    queue = presence.game_events
    with queue.reserve("r", time) as (_, first):
        assert first is None
        with queue.reserve("r", time) as (_, parent):
            assert not parent.done()
        with queue.reserve("r", time) as (_, pending):
            assert not pending.done()
    assert pending.done()
    with queue.reserve("r", time) as (_, last):
        assert last is None


def test_batch_failure_is_reported_to_all_waiters():
    from storage.batch import BatchUncertain

    async def scenario():
        batch = AsyncBatch()
        batch.supports_results = True
        calls = []

        async def lose(payload):
            calls.append(payload)
            raise TimeoutError()

        batch.post = lose
        results = await asyncio.gather(*(
            batch.execute("db", text("SELECT :id"), {"id": i}) for i in range(10)
        ), return_exceptions=True)
        assert len(calls) == 1
        assert len(calls[0]["batch"]) == 10
        assert all(isinstance(error, BatchUncertain) for error in results)

    asyncio.run(scenario())


@pytest.mark.parametrize("engine", ["d1"], indirect=True)
@pytest.mark.parametrize("lost", [False, True])
def test_success_response_requires_confirmed_commit_and_released_lock(engine, active_game, monkeypatch, lost):
    coordinator, users, room_id, host, action = active_game
    batch = AsyncBatch()
    post = batch.post
    sent = []

    async def send(payload):
        assert not sent
        result = await post(payload)
        assert not sent
        if lost:
            raise TimeoutError()
        return result

    async def confirm():
        lock = coordinator.presence.lock(room_id)
        assert lock.acquire(blocking=False)
        lock.release()
        assert coordinator.presence.recovery.pending_update(room_id) is None
        assert coordinator.rooms.find_by_id(room_id).session.state.words == ("사과",)
        sent.append(True)

    async def scenario():
        monkeypatch.setattr(batch, "post", send)
        submitter = WordSubmission(
            GuestSession(host, int(time()) + 60), coordinator, users,
            partial(coordinator.rooms.repository.update_game_async, database="database", batch=batch), CapacityLimiter(1),
        )
        assert await submitter.submit(room_id, action, confirmed=confirm)
        assert sent == [True]

    asyncio.run(scenario())


def test_shared_sql_requires_worker_support_and_identical_statements():
    async def scenario():
        batch = AsyncBatch()
        calls = []

        async def post(payload):
            calls.append(payload)
            return {"results": [True] * len(payload["batch"]), "sharedSql": len(calls) != 3}

        batch.post = post
        first = text("SELECT :id")
        second = text("SELECT :id + 1")

        async def pair(stmt):
            return await asyncio.gather(batch.execute("db", first, {"id": 1}), batch.execute("db", stmt, {"id": 2}))

        assert await batch.execute("db", first, {"id": 0})
        assert "sharedSql" not in calls[0]
        assert await pair(second) == [True, True]
        assert "sharedSql" not in calls[1]
        assert [item["sql"] for item in calls[1]["batch"]] == ["SELECT ?", "SELECT ? + 1"]
        assert await pair(first) == [True, True]
        assert calls[2]["sharedSql"] == "SELECT ?"
        assert calls[2]["batch"] == [[1], [2]]
        assert await pair(first) == [True, True]
        assert "sharedSql" not in calls[3]

    asyncio.run(scenario())
