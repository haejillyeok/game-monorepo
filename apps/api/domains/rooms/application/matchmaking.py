from collections.abc import Callable

from domains.games.domain import GameRules
from domains.rooms.application.mapper import RoomRestoreError
from domains.rooms.application.presence import RoomPresence
from domains.rooms.application.service import RoomService
from domains.rooms.domain import errors

CANDIDATE_PAGE = 20


class RoomMatchmakingService:
    """후보 조회 트랜잭션을 끝낸 뒤 한 객실씩 입장을 요청한다."""

    def __init__(
        self, rooms: RoomService, presence: RoomPresence, try_candidate: Callable[[str, int], bool],
    ):
        self.rooms = rooms
        self.presence = presence
        self.try_candidate = try_candidate

    def quick_join(self, user_id: int, *, game_type: str | None = None) -> str:
        self.rooms.require_no_transaction()
        game = self.rooms.games.resolve(game_type)
        with self.presence.recovery.quick_join(user_id) as confirmed:
            if confirmed is not None and self._can_reuse(confirmed, user_id, game):
                return confirmed
            return self._find_candidate(user_id, game)

    def _can_reuse(self, room_id: str, user_id: int, game: GameRules) -> bool:
        key = room_id, user_id
        with self.presence.lock(room_id):
            if not self.presence.recovery.has_result(key):
                return False
            if self.presence.change_deferred(key):
                raise errors.RoomVersionConflictError()
            if self.presence.awaiting_first_socket(key) and not self.presence.expired(key):
                try:
                    with self.rooms.transaction():
                        room = self.rooms.find_by_id(room_id)
                except RoomRestoreError:
                    self.presence.quarantine(room_id)
                    return False
                if room is not None and room.game_type == game.game_type and user_id in room.members:
                    return True
                raise errors.RoomVersionConflictError()

            self.presence.recovery.clear_result(key)
            return False

    def _find_candidate(self, user_id: int, game: GameRules) -> str:
        after = None
        expiring = {room_id for room_id, _ in self.presence.due()}
        while True:
            with self.rooms.transaction():
                candidates = self.rooms.repository.candidates(
                    user_id, CANDIDATE_PAGE, after, self.presence.excluded_rooms(), expiring,
                    game.game_type, game.policy.max_players,
                )
            for candidate in candidates:
                room_id = candidate.id
                try:
                    if self._join_candidate(room_id, user_id):
                        return room_id
                except (
                    errors.RoomNotFoundError, errors.RoomFullError, errors.RoomNotWaitingError,
                    errors.InvalidRoomPasswordError, errors.AlreadyJoinedError,
                ):
                    continue
            if len(candidates) < CANDIDATE_PAGE:
                raise errors.RoomUnavailableError()
            after = candidates[-1]

    def _join_candidate(self, room_id: str, user_id: int) -> bool:
        try:
            return self.try_candidate(room_id, user_id)
        except errors.RoomVersionConflictError:
            return self.try_candidate(room_id, user_id)
