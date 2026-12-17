import asyncio
from contextlib import asynccontextmanager

from anyio import CancelScope
from fastapi import WebSocket
from sqlalchemy.orm import Session

from bootstrap.rooms import get_room_service
from bootstrap.users import get_user_service
from domains.rooms.application.coordinator import RoomCoordinator
from domains.rooms.application.presence import Connection, Listener, Membership, RoomListener, RoomPresence
from domains.rooms.application.query import RoomQueryService, RoomDetail
from storage.database import get_engine


def snapshot(presence: RoomPresence, key: Membership, token: Listener) -> RoomDetail:
    with Session(get_engine()) as session:
        query = RoomQueryService(get_room_service(session), get_user_service(session), presence)
        return query.snapshot(key, token)


def send_chat(presence: RoomPresence, key: Membership, token: RoomListener, public_id: str, text: str) -> str:
    with Session(get_engine()) as session:
        coordinator = RoomCoordinator(get_room_service(session), presence)
        return coordinator.send_chat(key, token, public_id, text)


def prepare_connection(presence: RoomPresence, key: Membership) -> Connection | None:
    with Session(get_engine()) as session:
        return RoomCoordinator(get_room_service(session), presence).prepare_connection(key)


@asynccontextmanager
async def room_connection(socket: WebSocket, key: Membership):
    presence = socket.state.presence
    loop = asyncio.get_running_loop()
    changed = asyncio.Event()

    token = RoomListener(lambda: loop.call_soon_threadsafe(changed.set))

    expected = await asyncio.to_thread(prepare_connection, presence, key)
    if expected is None:
        await socket.close(code=1008)
        yield None
        return

    await socket.accept()
    # 등록 중 취소돼도 스레드가 끝난 뒤 이번 소켓의 토큰만 제거한다.
    pending = asyncio.create_task(asyncio.to_thread(presence.confirm_connection, key, expected, token))
    try:
        if not await asyncio.shield(pending):
            await socket.close(code=1008)
            yield None
            return
        yield token, changed
    finally:
        with CancelScope(shield=True):
            if await pending:
                await asyncio.to_thread(presence.detach, key, token)
