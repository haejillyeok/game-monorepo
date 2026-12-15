from functools import partial
from typing import Annotated

from fastapi import Cookie, Depends

from bootstrap.database import SessionDependency
from config import Settings
from domains.users.application.service import UserService
from domains.users.infrastructure.guest_tokens import GuestTokens
from domains.users.infrastructure.sql_repository import SQLUserRepository
from storage.transaction import transaction


def get_user_service(session: SessionDependency) -> UserService:
    return UserService(SQLUserRepository(session), partial(transaction, session))


def get_guest_tokens() -> GuestTokens:
    return GuestTokens(Settings().jwt_secret.get_secret_value())


def get_current_user_id(
    tokens: GuestTokensDependency,
    guest_session: Annotated[str | None, Cookie()] = None,
) -> int:
    return tokens.verify(guest_session).user_id


UserServiceDependency = Annotated[UserService, Depends(get_user_service)]
GuestTokensDependency = Annotated[GuestTokens, Depends(get_guest_tokens)]
CurrentUserId = Annotated[int, Depends(get_current_user_id)]
