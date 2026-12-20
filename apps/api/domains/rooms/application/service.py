from collections.abc import Generator
from contextlib import contextmanager
from enum import Enum, auto

from domains.games.domain import GameStateValidationError, PlayerAction, TurnDeadline
from domains.games.registry import GameRegistry
from domains.rooms.application.mapper import RoomRestoreError, restore_room, room_record
from domains.rooms.application.repository import RoomRecord, RoomRepository
from domains.rooms.domain.errors import RoomNotFoundError, RoomVersionConflictError
from domains.rooms.domain.room import KEEP_PASSWORD, Room, RoomStatus
from domains.transaction import Transaction


class ActionResult(Enum):
    APPLIED = auto()
    DUPLICATE = auto()
    IGNORED = auto()


class RoomService:
    def __init__(self, repository: RoomRepository, transaction: Transaction, games: GameRegistry):
        self.repository = repository
        self.transaction = transaction
        self.games = games

    def require_no_transaction(self) -> None:
        if self.repository.in_transaction():
            raise RuntimeError("DB 트랜잭션을 종료한 뒤 객실 잠금을 획득해야 합니다.")

    def find_by_id(self, room_id: str) -> Room | None:
        record = self.repository.find_by_id(room_id)
        return restore_room(record, self.games) if record is not None else None

    def new_room(self, name: str, host_id: int, password: str | None, *, game_type: str | None = None) -> Room:
        return Room(name, host_id, password, game=self.games.resolve(game_type))

    def create(self, room: Room) -> None:
        if not room.uses_rules(self.games.resolve(room.game_type)):
            raise ValueError("객실을 생성한 게임 구현이 등록된 구현과 다릅니다.")
        record = room_record(room, version=1)
        if room.session is not None:
            restore_room(record, self.games)
        with self.transaction():
            if not self.repository.insert(record):
                raise RoomVersionConflictError()

    def join(self, room_id: str, user_id: int, password: str | None = None) -> None:
        with self._edit(room_id) as room:
            room.join(user_id, password)

    def leave(self, room_id: str, user_id: int) -> Room:
        with self._edit(room_id) as room:
            room.leave(user_id)
        return room

    def expire_finished(self, room_id: str, users: list[int]) -> bool:
        with self._edit(room_id) as room:
            if room.status != RoomStatus.FINISHED or not set(users).issubset(room.members):
                return False
            for user in users:
                room.leave(user)
        return True

    def set_ready(self, room_id: str, user_id: int, ready: bool) -> None:
        with self._edit(room_id) as room:
            room.set_ready(user_id, ready)

    def rematch(self, room_id: str, user_id: int, match_id: str) -> None:
        with self._edit(room_id) as room:
            room.rematch(user_id, match_id)

    def start(self, room_id: str, user_id: int) -> Room:
        with self._edit(room_id) as room:
            room.start(user_id)
        return room

    def prepare_saved_action(
        self, record: RoomRecord, current: Room, action: PlayerAction,
    ) -> tuple[Room, RoomRecord] | None:
        room = current.copy_for_action()
        if not room.apply_action(action):
            return None

        updated = room_record(room, record.version, previous_status=record.status)
        try:
            restore_room(updated, self.games)
        except RoomRestoreError as exc:
            raise GameStateValidationError("저장할 판을 복원할 수 없습니다.") from exc

        return room, updated

    def apply_action(self, room_id: str, action: PlayerAction | TurnDeadline) -> tuple[Room, ActionResult]:
        with self._edit(room_id) as room:
            changed = room.apply_action(action)
        if changed:
            return room, ActionResult.APPLIED
        session = room.session
        if (isinstance(action, PlayerAction) and session and action.match_id == session.match_id
                and action.user_id in room.members and action.key in session.processed):
            return room, ActionResult.DUPLICATE
        return room, ActionResult.IGNORED

    def configure(
        self, room_id: str, user_id: int, name: str | None = None,
        *, password: str | None | KEEP_PASSWORD = KEEP_PASSWORD,
    ) -> None:
        with self._edit(room_id) as room:
            room.configure(user_id, room.name if name is None else name, password=password)

    @contextmanager
    def _edit(self, room_id: str) -> Generator[Room]:
        """변경에 성공하면 조회한 버전으로 한 번만 저장한다."""
        with self.transaction():
            record = self.repository.find_by_id(room_id)
            if record is None:
                raise RoomNotFoundError()

            room = restore_room(record, self.games)
            original = room_record(room, record.version)
            yield room

            updated = room_record(room, record.version, previous_status=record.status)
            if updated == original:
                return
            if room.session is not None and room.status != RoomStatus.CLOSED:
                # 새 전이의 오류로 이전까지 정상인 저장 레코드를 격리하지 않는다.
                try:
                    restore_room(updated, self.games)
                except RoomRestoreError as exc:
                    raise GameStateValidationError("저장할 판을 복원할 수 없습니다.") from exc
            if not self.repository.update(updated):
                raise RoomVersionConflictError()
