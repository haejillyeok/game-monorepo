from typing import Annotated

from fastapi import Depends

from storage.d1 import D1GameRepository
from storage.games import GameRepository


def get_game_repository() -> GameRepository:
    return D1GameRepository()


# 전적을 다루는 라우트는 이 타입을 매개변수로 받는다.
GameRepositoryDependency = Annotated[GameRepository, Depends(get_game_repository)]
