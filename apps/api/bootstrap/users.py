from typing import Annotated

from fastapi import Depends

from domains.users.domain.repository import UserRepository
from domains.users.infrastructure.sql_repository import SQLUserRepository
from bootstrap.database import SessionDependency


def get_user_repository(session: SessionDependency) -> UserRepository:
    return SQLUserRepository(session)


UserRepositoryDependency = Annotated[UserRepository, Depends(get_user_repository)]
