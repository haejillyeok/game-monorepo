from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from bootstrap.rooms import RoomServiceDependency, get_room_service
from domains.rooms.application.coordinator import RoomCoordinator
from domains.rooms.application.presence import RoomPresence, RoomWork
from storage.database import get_engine


async def get_room_presence(request: Request) -> RoomPresence:
    return request.state.presence


RoomPresenceDependency = Annotated[RoomPresence, Depends(get_room_presence)]


async def get_coordinator(rooms: RoomServiceDependency, presence: RoomPresenceDependency) -> RoomCoordinator:
    return RoomCoordinator(rooms, presence)


CoordinatorDependency = Annotated[RoomCoordinator, Depends(get_coordinator)]


def run_work(presence: RoomPresence, room_id: str, work: RoomWork):
    with Session(get_engine()) as session:
        coordinator = RoomCoordinator(get_room_service(session), presence)
        coordinator.process_work(room_id, work)


def recover(presence: RoomPresence):
    with Session(get_engine()) as session:
        RoomCoordinator(get_room_service(session), presence).recover()
