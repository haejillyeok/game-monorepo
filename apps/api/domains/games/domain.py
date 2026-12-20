from abc import ABC, abstractmethod
from dataclasses import dataclass, field, fields, is_dataclass, replace
from functools import lru_cache
from math import isfinite
from typing import Protocol, runtime_checkable
from uuid import uuid4


@dataclass(frozen=True, kw_only=True)
class GamePolicy:
    min_players: int
    max_players: int
    require_ready: bool
    start_requirement: str | None = None

    def __post_init__(self):
        if type(self.min_players) is not int or type(self.max_players) is not int:
            raise ValueError("참가 인원은 정수여야 합니다.")
        if not 1 <= self.min_players <= self.max_players:
            raise ValueError("게임 참가 인원 범위가 잘못되었습니다.")

    def can_start(self, members: tuple[int, ...], ready: frozenset[int]) -> bool:
        if not self.min_players <= len(members) <= self.max_players:
            return False
        return not self.require_ready or ready == frozenset(members[1:])


@dataclass(frozen=True, order=True)
class EventKey:
    source: str
    user_id: int
    request_id: str

    def __post_init__(self):
        if not isinstance(self.source, str) or not self.source.strip():
            raise ValueError("이벤트 종류가 필요합니다.")
        if type(self.user_id) is not int or self.user_id <= 0:
            raise ValueError("참가자 ID가 잘못되었습니다.")
        if not isinstance(self.request_id, str) or not self.request_id.strip() or len(self.request_id) > 128:
            raise ValueError("행동 요청 ID는 1~128자로 지정해야 합니다.")


@lru_cache(maxsize=1024, typed=True)
def _restored_key(source: str, user_id: int, request_id: str) -> EventKey:
    return EventKey(source, user_id, request_id)


@dataclass(frozen=True)
class GameEvent(ABC):
    match_id: str
    key: EventKey = field(init=False)

    @abstractmethod
    def __post_init__(self): ...


@dataclass(frozen=True)
class PlayerAction(GameEvent):
    user_id: int
    received_at: float
    request_id: str

    def __post_init__(self):
        object.__setattr__(self, "key", EventKey("action", self.user_id, self.request_id))


@dataclass(frozen=True)
class PlayerLeft(GameEvent):
    user_id: int
    remaining: tuple[int, ...]

    def __post_init__(self):
        # 같은 판에서 이탈한 참가자는 재입장할 수 없다.
        object.__setattr__(self, "key", EventKey("departure", self.user_id, "leave"))


@dataclass(frozen=True)
class TurnDeadline:
    match_id: str
    deadline: float
    now: float


class InvalidAction(ValueError):
    pass


@dataclass(frozen=True)
class PlayerResult:
    role: str
    score: int
    rank: int | None


@dataclass(frozen=True)
class MatchResult:
    end_reason: str
    # 판을 시작한 순서가 결과의 자리 번호가 된다. 이탈해도 자리를 유지한다.
    players: tuple[PlayerResult, ...]


@runtime_checkable
class RankedGameState(Protocol):
    def final_result(self) -> MatchResult: ...


class GameState(Protocol):
    @property
    def finished(self) -> bool: ...

    @property
    def next_deadline(self) -> float | None: ...

    def apply(self, event: GameEvent | TurnDeadline) -> "GameState": ...

    def dump(self) -> dict[str, object]: ...

    def view(self, user_id: int) -> dict[str, object]: ...


class GameRules(Protocol):
    @property
    def game_type(self) -> str: ...

    @property
    def policy(self) -> GamePolicy: ...

    def start(self, members: tuple[int, ...]) -> GameState: ...

    def restore(self, members: tuple[int, ...], data: dict[str, object]) -> GameState: ...


class GameStateValidationError(TypeError):
    """게임 상태가 실행 계약을 위반했다."""


class GameRestoreError(ValueError):
    """저장된 판의 데이터가 게임의 복원 계약을 위반했다."""


class GameData(dict):
    """게임 구현이 필수 저장 필드를 읽을 때의 누락만 복원 오류로 분류한다."""

    def __missing__(self, key):
        raise GameRestoreError(f"필수 게임 상태 필드가 없습니다. {key}")


SCALARS = frozenset((str, int, float, bool, bytes, type(None)))


def _require_immutable(value: object):
    if type(value) in (tuple, frozenset):
        for item in value:
            if type(item) not in SCALARS:
                _require_immutable(item)
        return
    if type(value) in SCALARS:
        return
    if is_dataclass(value) and not isinstance(value, type) and type(value).__dataclass_params__.frozen:
        for field in fields(value):
            _require_immutable(getattr(value, field.name))
        return
    raise GameStateValidationError("게임 상태는 중첩 필드까지 불변이어야 합니다.")


@dataclass(frozen=True)
class GameSession:
    game_type: str
    match_id: str
    state: GameState
    processed: frozenset[EventKey] = frozenset()

    def __post_init__(self):
        _require_immutable(self.state)
        if not is_dataclass(self.state) or type(self.state.finished) is not bool:
            raise GameStateValidationError("게임 상태와 종료 여부를 확인하세요.")
        deadline = self.state.next_deadline
        if deadline is not None and not (type(deadline) is int or type(deadline) is float and isfinite(deadline)):
            raise GameStateValidationError("다음 실행 시각은 유한한 숫자여야 합니다.")

    @classmethod
    def start(cls, rules: GameRules, members: tuple[int, ...]) -> "GameSession":
        return cls(rules.game_type, str(uuid4()), rules.start(members))

    @classmethod
    def restore(
        cls, rules: GameRules, match_id: str, members: tuple[int, ...], data: dict[str, object],
    ) -> "GameSession":
        # 버전이 없는 기존 판에는 처리 기록이 없다.
        processed = frozenset()
        if "session_version" in data:
            if type(data["session_version"]) is not int or data["session_version"] != 1:
                raise GameRestoreError("지원하지 않는 판 저장 형식입니다.")
            payload = data.get("state")
            if not isinstance(payload, dict):
                raise GameRestoreError("판 저장 형식이 올바르지 않습니다.")
            processed = cls._restore_history(members, data.get("processed"))
            data = payload

        try:
            state = rules.restore(members, GameData(data))
            return cls(rules.game_type, match_id, state, processed)
        except GameStateValidationError as exc:
            raise GameRestoreError("저장된 게임 상태가 올바르지 않습니다.") from exc

    @staticmethod
    def _restore_history(members: tuple[int, ...], actions: object) -> frozenset[EventKey]:
        if not isinstance(actions, list):
            raise GameRestoreError("판 처리 기록이 목록이 아닙니다.")

        processed: set[EventKey] = set()
        for raw in actions:
            if not isinstance(raw, list) or len(raw) != 3:
                raise GameRestoreError("처리한 요청의 식별자가 올바르지 않습니다.")
            try:
                key = _restored_key(*raw)
            except (TypeError, ValueError) as exc:
                raise GameRestoreError("처리한 요청의 식별자가 올바르지 않습니다.") from exc

            if key.source == "departure":
                if key.request_id != "leave" or key.user_id in members:
                    raise GameRestoreError("이탈 기록과 현재 참가자가 일치하지 않습니다.")
            elif key.source != "action":
                raise GameRestoreError("알 수 없는 이벤트 종류입니다.")
            processed.add(key)

        if len(processed) != len(actions):
            raise GameRestoreError("중복된 처리 기록입니다.")
        return frozenset(processed)

    def dump(self) -> dict[str, object]:
        return {
            "session_version": 1,
            "state": self.state.dump(),
            "processed": [
                list(key) for key in sorted((k.source, k.user_id, k.request_id) for k in self.processed)
            ],
        }

    def apply(self, event: GameEvent | TurnDeadline) -> "GameSession":
        if event.match_id != self.match_id or self.state.finished:
            return self

        if isinstance(event, TurnDeadline):
            if event.deadline != self.state.next_deadline or event.now < event.deadline:
                return self
            return replace(self, state=self.state.apply(event))

        key = event.key
        if key in self.processed:
            return self
        return replace(self, state=self.state.apply(event), processed=self.processed | {key})
