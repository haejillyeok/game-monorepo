from functools import partial
from typing import Annotated

from fastapi import Depends

from bootstrap.database import SessionDependency
from domains.rooms.application.service import RoomService
from domains.rooms.infrastructure.sql_repository import SQLRoomRepository
from storage.transaction import transaction


def get_room_service(session: SessionDependency) -> RoomService:
    return RoomService(SQLRoomRepository(session), partial(transaction, session))


RoomServiceDependency = Annotated[RoomService, Depends(get_room_service)]
