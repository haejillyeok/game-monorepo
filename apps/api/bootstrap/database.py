from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from storage.database import get_engine


async def request_engine() -> Engine:
    return get_engine()


async def get_session(engine: Annotated[Engine, Depends(request_engine)]) -> AsyncIterator[Session]:
    with Session(engine) as session:
        yield session


SessionDependency = Annotated[Session, Depends(get_session)]
