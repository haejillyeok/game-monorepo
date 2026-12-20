from functools import partial
from typing import Annotated

from fastapi import Cookie, Depends
from starlette.requests import HTTPConnection

from bootstrap.database import SessionDependency
from config import Settings
from domains.users.application.service import UserService
from domains.users.infrastructure.guest_tokens import GuestTokens
from domains.users.infrastructure.sql_repository import SQLUserRepository
from storage.transaction import transaction


def get_user_service(session: SessionDependency) -> UserService:
    return UserService(SQLUserRepository(session), partial(transaction, session))


def create_guest_tokens() -> GuestTokens:
    return GuestTokens(Settings().jwt_secret.get_secret_value())


def get_guest_tokens(connection: HTTPConnection = None) -> GuestTokens:
    tokens = getattr(connection.state, "guest_tokens", None) if connection is not None else None
    return tokens if tokens is not None else create_guest_tokens()


async def request_tokens(connection: HTTPConnection) -> GuestTokens:
    return get_guest_tokens(connection)


async def request_users(session: SessionDependency) -> UserService:
    return get_user_service(session)


def get_current_user_id(
    tokens: GuestTokensDependency,
    guest_session: Annotated[str | None, Cookie()] = None,
) -> int:
    return tokens.verify(guest_session).user_id


UserServiceDependency = Annotated[UserService, Depends(request_users)]
GuestTokensDependency = Annotated[GuestTokens, Depends(request_tokens)]
CurrentUserId = Annotated[int, Depends(get_current_user_id)]
