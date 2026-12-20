from contextlib import asynccontextmanager
from functools import partial
from weakref import WeakValueDictionary

from anyio import CapacityLimiter
from fastapi import FastAPI

from bootstrap import presence
from bootstrap.background import BackgroundJob, run_jobs
from bootstrap.room_tasks import RoomTaskManager
from bootstrap.users import get_guest_tokens
from storage.async_batch import AsyncBatch


@asynccontextmanager
async def lifespan(app: FastAPI):
    manager = RoomTaskManager()
    recovery = BackgroundJob(
        name="객실 접속 상태 복구",
        action=partial(presence.recover, manager.presence),
        interval=5,
        repeat=False,
    )
    try:
        async with run_jobs(recovery), AsyncBatch() as batch:
            yield {
                "presence": manager.presence,
                "snapshot_locks": WeakValueDictionary(),
                "async_batch": batch,
                "recovery_limit": CapacityLimiter(4),
                "guest_tokens": get_guest_tokens(),
            }
    finally:
        await manager.close()
