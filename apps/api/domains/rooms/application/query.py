from dataclasses import dataclass

from domains.rooms.application.mapper import RoomRestoreError
from domains.rooms.application.presence import RoomPresence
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
class RoomDetail:
    id: str
    name: str
    status: RoomStatus
    is_private: bool
    members: list[Member]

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

        return cls(room.id, room.name, room.status, room.is_private, members)


class RoomQueryService:
    def __init__(self, rooms: RoomService, users: UserService, presence: RoomPresence):
        self.rooms = rooms
        self.users = users
        self.presence = presence

    def search(self, user_id: int, query: str, limit: int, offset: int) -> list[RoomSummary]:
        return self.rooms.repository.search(
            user_id, query.strip(), limit, offset, self.presence.quarantined.copy(),
        )

    def get_detail(self, room_id: str, user: User) -> RoomDetail:
        if room_id in self.presence.quarantined:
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
            return RoomDetail.from_room(room, profiles)
        except RoomMemberUnavailableError:
            self.rooms.require_no_transaction()
            with self.presence.lock(room_id):
                with self.rooms.transaction():
                    missing = self.rooms.repository.missing_profiles([room_id])
                if missing:
                    self.presence.quarantine(room_id)
            raise
