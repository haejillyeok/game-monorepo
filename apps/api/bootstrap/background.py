import asyncio
import logging
from collections.abc import Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass(frozen=True, kw_only=True)
class BackgroundJob:
    name: str
    action: Callable[[], None]
    interval: float
    repeat: bool

    def __post_init__(self):
        if self.interval <= 0:
            raise ValueError("작업 간격은 0초보다 길어야 합니다.")

    async def run(self, stopping: asyncio.Event):
        delay = self.interval if self.repeat else 0
        while not stopping.is_set():
            if delay:
                try:
                    await asyncio.wait_for(stopping.wait(), timeout=delay)
                    return
                except TimeoutError:
                    if stopping.is_set():
                        return

            try:
                await asyncio.to_thread(self.action)
            except Exception:
                logger.exception("%s 실패. %g초 후 다시 시도합니다.", self.name, self.interval)
            else:
                if not self.repeat:
                    return
            delay = self.interval


@asynccontextmanager
async def run_jobs(*jobs: BackgroundJob):
    stopping = asyncio.Event()
    async with asyncio.TaskGroup() as group:
        for job in jobs:
            group.create_task(job.run(stopping), name=job.name)
        try:
            yield
        finally:
            stopping.set()
