import asyncio
from threading import Event

from bootstrap.room_tasks import RoomTaskManager
from domains.rooms.application.recovery import PendingMembership


async def until(condition):
    async with asyncio.timeout(2):
        while not condition():
            await asyncio.sleep(0.005)


def test_slow_room_does_not_delay_another_room(monkeypatch):
    started = Event()
    release = Event()
    calls = []

    def process(presence, room_id, work):
        calls.append(room_id)
        if room_id == "slow":
            started.set()
            release.wait(3)
        with presence.lock(room_id):
            presence.forget((room_id, 1))

    monkeypatch.setattr("bootstrap.presence.run_work", process)

    async def scenario():
        manager = RoomTaskManager()
        try:
            manager.presence.expect(("slow", 1), 0)
            await until(started.is_set)
            manager.presence.expect(("fast", 1), 0)
            await until(lambda: "fast" in calls and "fast" not in manager.active_rooms())
            assert list(manager.active_rooms()) == ["slow"]
            release.set()
            await until(lambda: not manager.active_rooms())
            assert calls == ["slow", "fast"]
        finally:
            release.set()
            await manager.close()

    asyncio.run(scenario())


def test_reconnect_reschedules_same_task_and_quarantine_removes_it(monkeypatch):
    calls = []
    monkeypatch.setattr("bootstrap.presence.run_work", lambda _, room, work: calls.append(room))

    async def scenario():
        manager = RoomTaskManager()
        presence = manager.presence
        key = ("room", 1)
        try:
            presence.expect(key, presence.clock() + 60)
            await until(lambda: "room" in manager.active_rooms())
            original = manager.task_for("room")
            with presence.lock("room"):
                presence.expect(key, presence.clock() + 0.02)
                presence.attach(key, lambda: None)
            await asyncio.sleep(0.05)
            assert not calls
            assert manager.task_for("room") is original
            with presence.lock("room"):
                presence.quarantine("room")
            await until(lambda: not manager.active_rooms())
        finally:
            await manager.close()

    asyncio.run(scenario())


def test_pending_creation_runs_without_members_and_shutdown_wakes_idle_rooms(monkeypatch):
    calls = []

    def process(presence, room_id, work):
        calls.append(room_id)
        with presence.lock(room_id):
            presence.recovery.clear_pending((room_id, 1))

    monkeypatch.setattr("bootstrap.presence.run_work", process)
    monkeypatch.setattr("domains.rooms.application.presence.RETRY_SECONDS", 0.01)

    async def scenario():
        manager = RoomTaskManager()
        manager.presence.attach(("idle", 1), lambda: None)
        manager.presence.recovery.mark_pending(("new", 1), PendingMembership(True, 10))
        await until(lambda: calls and list(manager.active_rooms()) == ["idle"])
        await asyncio.wait_for(manager.close(), 1)
        assert not manager.active_rooms()
        assert calls == ["new"]

    asyncio.run(scenario())


def test_last_disconnect_retries_failed_expiry_and_releases_room(monkeypatch):
    calls = []

    def process(presence, room_id, work):
        calls.append(room_id)
        if len(calls) == 1:
            raise RuntimeError("퇴장 실패")
        with presence.lock(room_id):
            presence.forget((room_id, 1))

    monkeypatch.setattr("bootstrap.presence.run_work", process)
    monkeypatch.setattr("domains.rooms.application.presence.RETRY_SECONDS", 0.01)
    monkeypatch.setattr("domains.rooms.application.presence.RECONNECT_SECONDS", 0.01)

    async def scenario():
        manager = RoomTaskManager()
        presence = manager.presence
        key = ("room", 1)
        first, last = Event(), Event()
        try:
            presence.restore(key)
            presence.attach(key, first.set)
            presence.attach(key, last.set)
            presence.detach(key, first.set)
            await until(lambda: "room" in manager.active_rooms())
            assert presence.get(key).deadline is None
            presence.detach(key, last.set)
            await until(lambda: not manager.active_rooms())
            assert calls == ["room", "room"]
        finally:
            await manager.close()

    asyncio.run(scenario())


def test_overdue_member_is_processed_despite_connection_changes(monkeypatch):
    async def scenario():
        manager = RoomTaskManager()
        presence = manager.presence
        schedule = presence.schedule
        checks = []
        processed = []

        def changing_schedule(room_id):
            snapshot = schedule(room_id)
            checks.append(room_id)
            if len(checks) <= 10:
                with presence.lock(room_id):
                    presence.attach((room_id, 2), lambda: None)
                notified = Event()
                manager.loop.call_soon_threadsafe(notified.set)
                assert notified.wait(1)
            return snapshot

        def process(*args):
            processed.append(len(checks))
            with presence.lock("room"):
                presence.forget(("room", 1))

        monkeypatch.setattr(presence, "schedule", changing_schedule)
        monkeypatch.setattr("bootstrap.presence.run_work", process)
        try:
            presence.expect(("room", 1), deadline=0)
            await until(lambda: processed)
            assert processed == [1]
        finally:
            await manager.close()

    asyncio.run(scenario())


def test_failed_expiry_does_not_delay_next_member(monkeypatch):
    calls = []

    def process(presence, room_id, work):
        calls.append(work.user_id)
        if len(calls) == 1:
            raise RuntimeError("첫 참가자 퇴장 실패")
        with presence.lock(room_id):
            presence.forget((room_id, work.user_id))

    monkeypatch.setattr("bootstrap.presence.run_work", process)
    monkeypatch.setattr("domains.rooms.application.presence.RETRY_SECONDS", 0.2)

    async def scenario():
        manager = RoomTaskManager()
        presence = manager.presence
        try:
            now = presence.clock()
            presence.expect(("room", 1), now)
            presence.expect(("room", 2), now + 0.03)
            await until(lambda: len(calls) == 3)
            assert calls == [1, 2, 1]
        finally:
            await manager.close()

    asyncio.run(scenario())


def test_pending_read_failure_does_not_release_expiry_or_spin(monkeypatch):
    async def scenario():
        manager = RoomTaskManager()
        presence = manager.presence
        now = 100
        presence.clock = lambda: now
        key = "room", 1
        calls = []

        def read_failure(presence, room_id, work):
            calls.append(work.kind)
            if work.kind == "membership":
                raise RuntimeError("저장 결과 조회 실패")
            with presence.lock(room_id):
                presence.forget((room_id, work.user_id))

        monkeypatch.setattr("bootstrap.presence.run_work", read_failure)
        try:
            presence.expect(key, deadline=90)
            presence.recovery.mark_pending(key, PendingMembership(False, 99))
            await until(lambda: calls)
            room = manager.task_for("room")
            pending, = presence.schedule("room")
            await until(lambda: room.schedule.scheduled_at(pending) == 101)
            presence.expect(("room", 2), deadline=100.5)
            now = 100.5
            manager.wake("room")
            await until(lambda: len(calls) >= 2)
            assert calls == ["membership", "expire"]
        finally:
            await manager.close()

    asyncio.run(scenario())
