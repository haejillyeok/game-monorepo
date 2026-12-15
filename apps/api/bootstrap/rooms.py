from typing import Annotated

from fastapi import Depends

from bootstrap.database import SessionDependency
from domains.rooms.domain.repository import RoomRepository
from domains.rooms.infrastructure.sql_repository import SQLRoomRepository


def get_room_repository(session: SessionDependency) -> RoomRepository:
    return SQLRoomRepository(session)


RoomRepositoryDependency = Annotated[RoomRepository, Depends(get_room_repository)]
