import asyncio
import logging
from dataclasses import asdict

from anyio import CancelScope
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from bootstrap.auth import CurrentUser
from bootstrap.connections import room_connection, snapshot
from domains.rooms.application.presence import Listener, Membership
from domains.rooms.domain.errors import NotInRoomError, RoomNotFoundError

from domains.users.domain.user import User

logger = logging.getLogger(__name__)
router = APIRouter()
PING_SECONDS = 5
PONG_TIMEOUT = 10


async def heartbeat(socket: WebSocket, started: asyncio.Event, changed: asyncio.Event):
    while True:
        await socket.send_text("ping")
        try:
            async with asyncio.timeout(PONG_TIMEOUT):
                message = await socket.receive()
        except TimeoutError:
            return 1001
        if message["type"] == "websocket.disconnect":
            return None
        if message.get("text") != "pong":
            return 1008
        if not started.is_set():
            started.set()
            changed.set()

        try:
            async with asyncio.timeout(PING_SECONDS):
                message = await socket.receive()
        except TimeoutError:
            continue
        return None if message["type"] == "websocket.disconnect" else 1008


async def send_snapshots(
    socket: WebSocket, key: Membership, user: User, token: Listener,
    changed: asyncio.Event, started: asyncio.Event,
):
    presence = socket.state.presence
    previous = None
    while True:
        await changed.wait()
        if not presence.connected(key, token):
            return 1000
        # 조회 중 발생한 변경은 다음 조회에 반영한다.
        changed.clear()
        if not started.is_set():
            continue
        try:
            detail = await asyncio.to_thread(snapshot, presence, key[0], user)
        except (NotInRoomError, RoomNotFoundError):
            return 1000
        except Exception:
            logger.exception("객실 상태 조회 실패")
            return 1011
        if not presence.connected(key, token):
            return 1000
        if detail != previous:
            await socket.send_json({"type": "room.snapshot", "data": asdict(detail)})
            previous = detail


@router.websocket("/rooms/{room_id}/ws")
async def room_websocket(socket: WebSocket, room_id: str, user: CurrentUser):
    key = room_id, user.id
    async with room_connection(socket, key) as connection:
        if connection is None:
            return
        token, changed = connection
        started = asyncio.Event()
        tasks = [
            asyncio.create_task(heartbeat(socket, started, changed)),
            asyncio.create_task(send_snapshots(socket, key, user, token, changed, started)),
        ]
        try:
            try:
                done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                code = next(task for task in tasks if task in done).result()
            finally:
                for task in tasks:
                    task.cancel()
                with CancelScope(shield=True):
                    await asyncio.gather(*tasks, return_exceptions=True)
            if code is not None:
                await socket.close(code=code)
        except (WebSocketDisconnect, OSError):
            pass
