import asyncio
from contextlib import asynccontextmanager

from anyio import CancelScope
from fastapi import WebSocket
from sqlalchemy.orm import Session

from bootstrap.rooms import get_room_service
from bootstrap.users import get_user_service
from domains.rooms.application.coordinator import RoomCoordinator
from domains.rooms.application.presence import Listener, Membership, RoomPresence
from domains.rooms.application.query import RoomQueryService, RoomDetail
from domains.users.domain.user import User
from storage.database import get_engine


def snapshot(presence: RoomPresence, room_id: str, user: User) -> RoomDetail:
    with Session(get_engine()) as session:
        query = RoomQueryService(get_room_service(session), get_user_service(session), presence)
        return query.get_detail(room_id, user)


def attach(presence: RoomPresence, key: Membership, token: Listener) -> bool:
    with Session(get_engine()) as session:
        return RoomCoordinator(get_room_service(session), presence).attach(key, token)


@asynccontextmanager
async def room_connection(socket: WebSocket, key: Membership):
    presence = socket.state.presence
    loop = asyncio.get_running_loop()
    changed = asyncio.Event()

    def token():
        loop.call_soon_threadsafe(changed.set)

    # 인증 만료로 작업이 취소돼도 등록 중인 스레드가 끝난 뒤 토큰을 제거한다.
    pending = asyncio.create_task(asyncio.to_thread(attach, presence, key, token))
    try:
        attached = await asyncio.shield(pending)
    except asyncio.CancelledError:
        with CancelScope(shield=True):
            if await pending:
                await asyncio.to_thread(presence.detach, key, token)
        raise

    if not attached:
        await socket.close(code=1008)
        yield None
        return

    try:
        await socket.accept()
        yield token, changed
    finally:
        with CancelScope(shield=True):
            await asyncio.to_thread(presence.detach, key, token)
