from collections.abc import Generator
from contextlib import contextmanager

from domains.rooms.application.mapper import restore_room, room_record
from domains.rooms.application.repository import RoomRepository
from domains.rooms.domain.errors import RoomNotFoundError, RoomVersionConflictError
from domains.rooms.domain.room import KEEP_PASSWORD, Room
from domains.transaction import Transaction


class RoomService:
    def __init__(self, repository: RoomRepository, transaction: Transaction):
        self.repository = repository
        self.transaction = transaction

    def require_no_transaction(self) -> None:
        if self.repository.in_transaction():
            raise RuntimeError("DB 트랜잭션을 종료한 뒤 객실 잠금을 획득해야 합니다.")

    def find_by_id(self, room_id: str) -> Room | None:
        record = self.repository.find_by_id(room_id)
        return restore_room(record) if record is not None else None

    def create(self, room: Room) -> None:
        record = room_record(room, version=1)
        with self.transaction():
            if not self.repository.insert(record):
                raise RoomVersionConflictError()

    def join(self, room_id: str, user_id: int, password: str | None = None) -> None:
        with self._edit(room_id) as room:
            room.join(user_id, password)

    def leave(self, room_id: str, user_id: int) -> None:
        with self._edit(room_id) as room:
            room.leave(user_id)

    def set_ready(self, room_id: str, user_id: int, ready: bool) -> None:
        with self._edit(room_id) as room:
            room.set_ready(user_id, ready)

    def start(self, room_id: str, user_id: int) -> None:
        with self._edit(room_id) as room:
            room.start(user_id)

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

            room = restore_room(record)
            original = room_record(room, record.version)
            yield room

            updated = room_record(room, record.version)
            if updated != original and not self.repository.update(updated):
                raise RoomVersionConflictError()
