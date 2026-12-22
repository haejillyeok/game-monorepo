"""외부 WebSocket 하나와 Go의 전용 Unix 스트림 하나를 연결한다."""
import asyncio
from struct import Struct
from urllib.parse import quote

from starlette.websockets import WebSocket, WebSocketDisconnect

# Go internal/transport/stream.go와 같은 형식이다. 음수는 종료 코드다.
SIZE = Struct("!i")
MAX_UPDATE = 8 << 20


class GameStreamProtocol(asyncio.StreamReaderProtocol):
    """메시지가 한 번에 도착하면 읽기 태스크를 깨우지 않고 브라우저로 보낸다."""

    try_send = None
    pending_bytes = 0

    def data_received(self, data: bytes):
        if self.try_send is not None:
            if not self.pending_bytes and len(data) >= SIZE.size:
                size, = SIZE.unpack_from(data)
                if 0 <= size <= MAX_UPDATE and len(data) == SIZE.size + size and self.try_send(data[SIZE.size:]):
                    return
            # 앞선 메시지가 브라우저에 도착하는 순서를 지키도록 대기 중인 바이트를 센다.
            self.pending_bytes += len(data)
        super().data_received(data)


async def open_stream(path: str):
    loop = asyncio.get_running_loop()
    reader = asyncio.StreamReader()
    protocol = GameStreamProtocol(reader)
    transport, _ = await loop.create_unix_connection(lambda: protocol, path)
    return reader, asyncio.StreamWriter(transport, protocol, reader, loop), protocol


def handshake(browser: WebSocket) -> bytes:
    path = quote(browser.scope["path"], safe="/")
    host = browser.headers.get("host", "")
    origin = browser.headers.getlist("origin")
    cookie = "; ".join(browser.headers.getlist("cookie"))
    if not host or len(origin) != 1 or any(c in host + origin[0] + cookie for c in "\r\n"):
        raise ValueError("잘못된 연결 헤더")

    return (
        f"GET {path} HTTP/1.1\r\nHost: game\r\n"
        "Connection: Upgrade\r\nUpgrade: game-stream-v1\r\n"
        f"X-Game-Host: {host}\r\nOrigin: {origin[0]}\r\nCookie: {cookie}\r\n\r\n"
    ).encode("latin-1")


async def browser_to_game(browser: WebSocket, writer: asyncio.StreamWriter):
    while True:
        message = await browser.receive()
        if message["type"] == "websocket.disconnect":
            return None
        if message.get("text") is None:
            return 1008
        data = message["text"].encode()
        writer.write(SIZE.pack(len(data)) + data)
        await writer.drain()


async def game_to_browser(browser: WebSocket, reader: asyncio.StreamReader, protocol: GameStreamProtocol):
    while True:
        size, = SIZE.unpack(await reader.readexactly(SIZE.size))
        if size < 0:
            return -size if -size in (1000, 1001, 1008, 1009) else 1011
        if size > MAX_UPDATE:
            return 1011
        data = await reader.readexactly(size)
        async with asyncio.timeout(5):
            await browser.send_text(data.decode())
        if protocol.try_send is not None:
            # 쓰기 대기 중 도착한 다음 메시지까지 모두 보낸 뒤 직접 전송을 재개한다.
            protocol.pending_bytes -= SIZE.size + size


async def relay(browser, reader, writer, protocol):
    incoming = asyncio.create_task(browser_to_game(browser, writer))
    outgoing = asyncio.create_task(game_to_browser(browser, reader, protocol))
    try:
        done, _ = await asyncio.wait((incoming, outgoing), return_when=asyncio.FIRST_COMPLETED)
        return (incoming if incoming in done else outgoing).result()
    finally:
        incoming.cancel()
        outgoing.cancel()
        await asyncio.gather(incoming, outgoing, return_exceptions=True)


async def room_socket(path: str, browser: WebSocket):
    writer = None
    try:
        packet = handshake(browser)
        async with asyncio.timeout(15):
            reader, writer, protocol = await open_stream(path)
            writer.write(packet)
            reply = await reader.readuntil(b"\r\n\r\n")
            if not reply.startswith(b"HTTP/1.1 101 "):
                await browser.close(code=1008)
                return
            await browser.accept()
            # Go는 승인 메시지를 받은 뒤에만 첫 프레임을 보낸다.
            protocol.try_send = browser.scope.get("extensions", {}).get("game.utf8", {}).get("try_send")
            writer.write(SIZE.pack(8) + b"accepted")
        code = await relay(browser, reader, writer, protocol)
    except WebSocketDisconnect:
        return
    except ValueError:
        code = 1008
    except (OSError, asyncio.IncompleteReadError, asyncio.LimitOverrunError):
        code = 1011
    finally:
        if writer is not None:
            writer.close()
    if code is not None:
        await browser.close(code=code)
