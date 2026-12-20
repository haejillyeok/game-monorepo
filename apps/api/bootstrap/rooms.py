from functools import partial
from typing import Annotated

from fastapi import Depends, Request

from bootstrap.database import SessionDependency
from bootstrap.games import GAMES
from bootstrap.users import UserServiceDependency
from domains.rooms.application.query import RoomQueryService
from domains.rooms.application.service import RoomService
from domains.rooms.infrastructure.sql_repository import SQLRoomRepository
from storage.transaction import transaction


def get_room_service(session: SessionDependency) -> RoomService:
    return RoomService(SQLRoomRepository(session), partial(transaction, session), GAMES)


async def room_service(session: SessionDependency) -> RoomService:
    return get_room_service(session)


RoomServiceDependency = Annotated[RoomService, Depends(room_service)]


def get_room_query_service(
    request: Request, rooms: RoomServiceDependency, users: UserServiceDependency,
) -> RoomQueryService:
    return RoomQueryService(rooms, users, request.state.presence)


RoomQueryDependency = Annotated[RoomQueryService, Depends(get_room_query_service)]
