from contextlib import asynccontextmanager
from functools import partial

from fastapi import FastAPI

from bootstrap import presence
from bootstrap.background import BackgroundJob, run_jobs
from bootstrap.room_tasks import RoomTaskManager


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
        async with run_jobs(recovery):
            yield {"presence": manager.presence}
    finally:
        await manager.close()
