from functools import partial
from typing import Annotated

from fastapi import Cookie, Depends

from bootstrap.database import SessionDependency
from config import Settings
from domains.users.application.service import UserService
from domains.users.domain.errors import GuestSessionRequiredError
from domains.users.domain.user import User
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
    if not guest_session:
        raise GuestSessionRequiredError()

    return tokens.verify(guest_session)


def get_current_user(user_id: CurrentUserId, service: UserServiceDependency) -> User:
    user = service.find_by_id(user_id)

    if user is None:
        raise GuestSessionRequiredError()

    return user


UserServiceDependency = Annotated[UserService, Depends(get_user_service)]
GuestTokensDependency = Annotated[GuestTokens, Depends(get_guest_tokens)]
CurrentUserId = Annotated[int, Depends(get_current_user_id)]
CurrentUser = Annotated[User, Depends(get_current_user)]
