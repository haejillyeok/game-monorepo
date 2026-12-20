from copy import deepcopy
from dataclasses import dataclass, replace
from time import time

from domains.games.domain import GameSession
from domains.rooms.application.mapper import RoomRestoreError, restore_room
from domains.rooms.application.presence import Listener, Membership, RoomPresence, SnapshotEntry
from domains.rooms.application.repository import RoomSummary
from domains.rooms.application.service import RoomService
from domains.rooms.domain.errors import NotInRoomError, RoomNotFoundError, RoomMemberUnavailableError
from domains.rooms.domain.room import Room, RoomStatus
from domains.users.application.service import UserService
from domains.users.domain.user import User


@dataclass(frozen=True)
class Member:
    public_id: str
    display_name: str
    tag: str
    is_host: bool
    ready: bool


@dataclass(frozen=True)
class GameView:
    game_type: str
    match_id: str
    state: dict[str, object]


@dataclass(frozen=True)
class RoomDetail:
    id: str
    name: str
    status: RoomStatus
    is_private: bool
    members: list[Member]
    game: GameView | None

    @classmethod
    def from_room(cls, room: Room, profiles: dict[int, User]) -> "RoomDetail":
        members = []
        for member_id in room.members:
            profile = profiles.get(member_id)
            if profile is None:
                raise RoomMemberUnavailableError()

            members.append(Member(
                public_id=profile.public_id,
                display_name=profile.display_name,
                tag=profile.tag,
                is_host=member_id == room.host_id,
                ready=member_id in room.ready_guests,
            ))

        return cls(room.id, room.name, room.status, room.is_private, members, None)

    def with_game(self, session: GameSession | None, user_id: int) -> "RoomDetail":
        if session is None:
            return self
        return self.with_public_game(session, deepcopy(session.state.view(user_id)))

    def with_public_game(self, session: GameSession, state: dict[str, object]) -> "RoomDetail":
        view = GameView(session.game_type, session.match_id, state)
        return replace(self, game=view)

    def remaining_ms(self) -> int | None:
        # 캐시된 판도 전송 시점마다 공개된 마감까지 남은 시간을 다시 계산한다.
        if self.game is None:
            return None
        deadline = self.game.state.get("deadline")
        if type(deadline) not in (int, float):
            return None
        return max(0, round((deadline - time()) * 1000))

    def for_delivery(self) -> "RoomDetail":
        return self.with_remaining(self.remaining_ms())

    def with_remaining(self, remaining: int | None) -> "RoomDetail":
        if remaining is None or self.game is None:
            return self
        state = {**self.game.state, "remaining_ms": remaining}
        return replace(self, game=replace(self.game, state=state))


class RoomQueryService:
    def __init__(self, rooms: RoomService, users: UserService, presence: RoomPresence):
        self.rooms = rooms
        self.users = users
        self.presence = presence

    def search(
        self, user_id: int, query: str, limit: int, offset: int, include_playing: bool = False,
        *, game_type: str | None = None,
    ) -> list[RoomSummary]:
        game = self.rooms.games.resolve(game_type)
        return self.rooms.repository.search(
            user_id, query.strip(), limit, offset, self.presence.excluded_rooms(),
            game.game_type, game.policy.max_players, include_playing,
        )

    def snapshot(self, key: Membership, token: Listener) -> RoomDetail:
        room_id, user_id = key
        self.rooms.require_no_transaction()
        with self.presence.lock(room_id):
            if not self.presence.connected(key, token):
                raise NotInRoomError()

            cached = self.presence.snapshots.get(room_id)
            if cached is not None:
                return cached.for_member(user_id).for_delivery()

            try:
                with self.rooms.transaction():
                    record = self.rooms.repository.find_by_id(room_id)
                    if record is None:
                        raise RoomNotFoundError()
                    room = restore_room(record, self.rooms.games)
                    profiles = self.users.find_by_ids(room.members)
                detail = RoomDetail.from_room(room, profiles)
            except (RoomRestoreError, RoomMemberUnavailableError) as exc:
                self.presence.quarantine(room_id)
                raise RoomNotFoundError() from exc

            entry = SnapshotEntry(room.members, detail, room.session, record, room)
            self.presence.snapshots.store(room_id, entry)
            return entry.for_member(user_id).for_delivery()

    def get_detail(self, room_id: str, user: User) -> RoomDetail:
        if self.presence.is_quarantined(room_id):
            raise RoomNotFoundError()
        try:
            with self.rooms.transaction():
                room = self.rooms.find_by_id(room_id)
        except RoomRestoreError as exc:
            self.rooms.require_no_transaction()
            with self.presence.lock(room_id):
                self.presence.quarantine(room_id)
            raise RoomNotFoundError() from exc
        if room is None:
            raise RoomNotFoundError()
        if user.id not in room.members:
            raise NotInRoomError()

        others = tuple(member_id for member_id in room.members if member_id != user.id)
        with self.users.transaction():
            profiles = self.users.find_by_ids(others) if others else {}
        profiles[user.id] = user
        try:
            return RoomDetail.from_room(room, profiles).with_game(room.session, user.id).for_delivery()
        except RoomMemberUnavailableError:
            self.rooms.require_no_transaction()
            with self.presence.lock(room_id):
                with self.rooms.transaction():
                    missing = self.rooms.repository.missing_profiles([room_id])
                if missing:
                    self.presence.quarantine(room_id)
            raise
