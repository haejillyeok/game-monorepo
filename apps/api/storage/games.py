from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


@dataclass(frozen=True)
class CompletedGame:
    id: str
    finished_at: datetime


class GameRepository(Protocol):
    """게임 로직에서 사용하는 전적 저장소 계약."""

    def find_by_id(self, game_id: str) -> CompletedGame | None: ...

    def save(self, game: CompletedGame) -> None: ...
