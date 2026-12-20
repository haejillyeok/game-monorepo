import asyncio
import logging

from bootstrap import presence as operations
from domains.rooms.application.presence import RETRY_SECONDS, RoomPresence, RoomWork
from domains.rooms.application.scheduling import RoomSchedule

logger = logging.getLogger(__name__)


class RoomTask:
    """객실 하나의 대기와 작업별 재시도를 관리한다."""

    def __init__(self, room_id: str, presence: RoomPresence):
        self.room_id = room_id
        self.presence = presence
        self.changed = asyncio.Event()
        self.stopping = False
        self.schedule = RoomSchedule[RoomWork]()

    def stop(self):
        self.stopping = True
        self.changed.set()

    async def _execute(self, job: RoomWork):
        try:
            await asyncio.to_thread(operations.run_work, self.presence, self.room_id, job)
        except Exception:
            logger.exception("객실 작업 실패. id=%s 작업=%s", self.room_id, job)
        self.schedule.reschedule(job, self.presence.clock())

    async def run(self):
        while not self.stopping:
            delay = await self.run_ready()
            if not self.stopping:
                await self._wait(delay)

    async def read_schedule(self):
        lock = self.presence.lock(self.room_id)
        if not lock.acquire(blocking=False):
            return await asyncio.to_thread(self.presence.schedule, self.room_id)
        try:
            return self.presence.schedule_locked(self.room_id)
        finally:
            lock.release()

    async def run_ready(self) -> float | None:
        """현재 처리할 작업을 실행하고 다음 대기 시간을 반환한다."""
        while not self.stopping:
            self.changed.clear()
            try:
                schedule = await self.read_schedule()
            except Exception:
                logger.exception("객실 기한 조회 실패. id=%s", self.room_id)
                return RETRY_SECONDS

            if self.stopping:
                return
            if schedule is None:
                if self.changed.is_set():
                    continue
                self.stop()
                return

            upcoming = self.schedule.next_work(schedule, self.presence.clock())
            if upcoming is None:
                return None

            job, deadline = upcoming
            delay = deadline - self.presence.clock()
            if delay <= 0:
                # 변경 알림이 쌓여도 지난 기한은 잠금 안에서 먼저 재검증한다.
                await self._execute(job)
            else:
                return delay

    async def _wait(self, delay: float | None):
        try:
            async with asyncio.timeout(delay):
                await self.changed.wait()
        except TimeoutError:
            pass


class RoomTaskManager:
    """등록과 해제는 이벤트 루프에서만 처리한다."""

    def __init__(self):
        self.loop = asyncio.get_running_loop()
        self.presence = RoomPresence(wake=self.wake)
        self._tasks: dict[str, RoomTask] = {}
        self._running: set[asyncio.Task] = set()
        self.stopping = False

    def task_for(self, room_id: str) -> RoomTask | None:
        return self._tasks.get(room_id)

    def active_rooms(self) -> frozenset[str]:
        return frozenset(self._tasks)

    def wake(self, room_id: str):
        self.loop.call_soon_threadsafe(self._schedule, room_id)

    def _schedule(self, room_id: str):
        if self.stopping:
            return
        if room := self._tasks.get(room_id):
            room.changed.set()
            return

        room = RoomTask(room_id, self.presence)
        self._tasks[room_id] = room
        task = self.loop.create_task(self._run(room), name=f"room:{room_id}")
        self._running.add(task)
        task.add_done_callback(self._running.discard)

    async def _run(self, room: RoomTask):
        try:
            await room.run()
        finally:
            del self._tasks[room.room_id]

    async def close(self):
        self.stopping = True
        for room in self._tasks.values():
            room.stop()
        await asyncio.gather(*self._running)
