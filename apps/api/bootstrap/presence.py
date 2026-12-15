import asyncio
import logging
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Request
from sqlalchemy.orm import Session

from bootstrap.rooms import RoomServiceDependency, get_room_service
from domains.rooms.application.coordinator import RoomCoordinator
from domains.rooms.application.presence import RoomPresence
from storage.database import get_engine

logger = logging.getLogger(__name__)


def get_room_presence(request: Request) -> RoomPresence:
    return request.state.presence


RoomPresenceDependency = Annotated[RoomPresence, Depends(get_room_presence)]


def get_coordinator(rooms: RoomServiceDependency, presence: RoomPresenceDependency) -> RoomCoordinator:
    return RoomCoordinator(rooms, presence)


CoordinatorDependency = Annotated[RoomCoordinator, Depends(get_coordinator)]


def sweep(presence: RoomPresence):
    for room_id in presence.pending_updates.copy():
        try:
            with Session(get_engine()) as session:
                RoomCoordinator(get_room_service(session), presence).reconcile_update(room_id)
        except Exception:
            logger.exception("객실 변경 결과를 확인하지 못했습니다. 다음 검사에서 재시도합니다.")

    for key in presence.pending.copy():
        try:
            with Session(get_engine()) as session:
                RoomCoordinator(get_room_service(session), presence).reconcile(key)
        except Exception:
            logger.exception("객실 저장 결과를 확인하지 못했습니다. 다음 검사에서 재시도합니다.")

    for key in presence.due():
        try:
            with Session(get_engine()) as session:
                RoomCoordinator(get_room_service(session), presence).expire(key)
        except Exception:
            logger.exception("객실 퇴장 처리 실패. 다음 검사에서 다시 시도합니다.")


def recover(presence: RoomPresence):
    with Session(get_engine()) as session:
        RoomCoordinator(get_room_service(session), presence).recover()


async def restore_on_startup(presence: RoomPresence):
    while True:
        try:
            await asyncio.to_thread(recover, presence)
            return
        except Exception:
            logger.exception("객실 접속 상태 복구 실패. 5초 후 다시 시도합니다.")
            await asyncio.sleep(5)


async def monitor(presence: RoomPresence):
    while True:
        await asyncio.sleep(1)
        try:
            await asyncio.to_thread(sweep, presence)
        except Exception:
            logger.exception("객실 만료 검사 실패. 다음 검사에서 다시 시도합니다.")


@asynccontextmanager
async def lifespan(app: FastAPI):
    presence = RoomPresence()
    tasks = [
        asyncio.create_task(restore_on_startup(presence)),
        asyncio.create_task(monitor(presence)),
    ]
    try:
        yield {"presence": presence}
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
