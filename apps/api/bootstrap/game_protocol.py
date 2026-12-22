"""Uvicorn의 압축 없는 텍스트 전송에만 사용하는 ASGI 확장."""
from struct import pack

from uvicorn.protocols.websockets.websockets_sansio_impl import WebSocketsSansIOProtocol
from websockets.protocol import OPEN


def text_frame(data: bytes) -> bytes:
    # 서버가 보내는 단일 텍스트 프레임은 마스킹하지 않는다.
    size = len(data)
    if size < 126:
        return bytes((0x81, size)) + data
    if size < 65536:
        return pack("!BBH", 0x81, 126, size) + data
    return pack("!BBQ", 0x81, 127, size) + data


class GameProtocol(WebSocketsSansIOProtocol):
    async def run_asgi(self):
        # 입력, 승인, 제어 프레임과 종료는 모두 Uvicorn이 관리한다.
        if not self.config.ws_per_message_deflate:
            self.scope["extensions"]["game.utf8"] = {"try_send": self.try_send_utf8}
        await super().run_asgi()

    def try_send_utf8(self, data: bytes) -> bool:
        if not self.writable.is_set() or self.disconnected or self.close_sent:
            return False
        if self.conn.state is not OPEN or self.transport.is_closing():
            return False
        self.transport.write(text_frame(data))
        return True
