import asyncio
from collections.abc import AsyncIterator
from time import time
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import Cookie, Depends, WebSocket, WebSocketException
from starlette.requests import HTTPConnection

from bootstrap.users import GuestTokensDependency, UserServiceDependency
from domains.users.application.service import UserService
from domains.users.domain.errors import GuestSessionRequiredError
from domains.users.domain.user import User


def valid_origin(socket: WebSocket) -> bool:
    origin = socket.headers.get("origin")
    if not origin:
        return False
    if origin == f"https://{socket.headers.get('host')}":
        return True

    loopback = {"localhost", "127.0.0.1", "::1"}
    try:
        source = urlsplit(origin)
    except ValueError:
        return False
    return (
        source.scheme == "http"
        and source.hostname in loopback
        and socket.url.hostname in loopback
    )


def active_user(users: UserService, user_id: int) -> User:
    with users.transaction():
        user = users.find_by_id(user_id)
        if user is None:
            raise GuestSessionRequiredError()
        return user


async def require_guest(
    connection: HTTPConnection,
    tokens: GuestTokensDependency,
    users: UserServiceDependency,
    guest_session: Annotated[str | None, Cookie()] = None,
) -> AsyncIterator[User]:
    socket = connection if isinstance(connection, WebSocket) else None
    if socket is not None and not valid_origin(socket):
        raise WebSocketException(code=1008)

    try:
        identity = tokens.verify(guest_session)
        user = await asyncio.to_thread(active_user, users, identity.user_id)
        remaining = identity.expires_at - time()
        if remaining <= 0:
            raise GuestSessionRequiredError()
    except GuestSessionRequiredError as exc:
        if socket is not None:
            raise WebSocketException(code=1008) from exc
        raise

    if socket is None:
        yield user
        return

    # 연결 중에는 최초 인증에 사용한 JWT의 만료 시각을 따른다.
    deadline = asyncio.timeout(remaining)
    try:
        async with deadline:
            yield user
    except TimeoutError:
        if not deadline.expired():
            raise
        await socket.close(code=1008)


CurrentUser = Annotated[User, Depends(require_guest)]
