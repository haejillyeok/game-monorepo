import asyncio

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from bootstrap.auth import CurrentUser
from bootstrap.connections import room_connection
from domains.rooms.application.presence import Membership, RoomPresence

router = APIRouter()
PING_SECONDS = 5
PONG_TIMEOUT = 10


async def heartbeat(socket: WebSocket, presence: RoomPresence, key: Membership, token: object):
    try:
        while presence.connected(key, token):
            await socket.send_text("ping")
            async with asyncio.timeout(PONG_TIMEOUT):
                message = await socket.receive()
            if message["type"] == "websocket.disconnect":
                return
            if message.get("text") != "pong":
                await socket.close(code=1008)
                return

            # 다음 확인 시각 전에도 연결 종료를 즉시 감지한다.
            try:
                async with asyncio.timeout(PING_SECONDS):
                    message = await socket.receive()
            except TimeoutError:
                continue
            if message["type"] != "websocket.disconnect":
                await socket.close(code=1008)
            return
        await socket.close(code=1000)
    except TimeoutError:
        await socket.close(code=1001)
    except (WebSocketDisconnect, OSError):
        pass


@router.websocket("/rooms/{room_id}/ws")
async def room_websocket(socket: WebSocket, room_id: str, user: CurrentUser):
    key = room_id, user.id
    async with room_connection(socket, key) as token:
        if token is not None:
            await heartbeat(socket, socket.state.presence, key, token)
