from domains.errors import DomainError, ErrorCode, ErrorKind


class RoomErrorCode(ErrorCode):
    ROOM_MEMBER_UNAVAILABLE = "ROOM_MEMBER_UNAVAILABLE"
    ROOM_UNAVAILABLE = "ROOM_UNAVAILABLE"
    ROOM_NOT_FOUND = "ROOM_NOT_FOUND"
    ROOM_VERSION_CONFLICT = "ROOM_VERSION_CONFLICT"
    ROOM_INVALID_NAME = "ROOM_INVALID_NAME"
    ROOM_INVALID_PASSWORD = "ROOM_INVALID_PASSWORD"
    ROOM_HOST_REQUIRED = "ROOM_HOST_REQUIRED"
    ROOM_GUEST_REQUIRED = "ROOM_GUEST_REQUIRED"
    ROOM_NOT_MEMBER = "ROOM_NOT_MEMBER"
    ROOM_ALREADY_JOINED = "ROOM_ALREADY_JOINED"
    ROOM_FULL = "ROOM_FULL"
    ROOM_NOT_WAITING = "ROOM_NOT_WAITING"
    ROOM_NOT_READY = "ROOM_NOT_READY"


class InvalidRoomNameError(DomainError):
    code = RoomErrorCode.ROOM_INVALID_NAME
    kind = ErrorKind.INVALID
    detail = "객실 이름을 입력해 주세요."


class InvalidRoomPasswordError(DomainError):
    code = RoomErrorCode.ROOM_INVALID_PASSWORD
    kind = ErrorKind.INVALID
    detail = "객실 비밀번호를 확인해 주세요."


class HostRequiredError(DomainError):
    code = RoomErrorCode.ROOM_HOST_REQUIRED
    kind = ErrorKind.CONFLICT
    detail = "방장만 할 수 있습니다."


class GuestRequiredError(DomainError):
    code = RoomErrorCode.ROOM_GUEST_REQUIRED
    kind = ErrorKind.CONFLICT
    detail = "손님만 준비 상태를 바꿀 수 있습니다."


class NotInRoomError(DomainError):
    code = RoomErrorCode.ROOM_NOT_MEMBER
    kind = ErrorKind.CONFLICT
    detail = "객실에 참가하지 않은 사용자입니다."


class AlreadyJoinedError(DomainError):
    code = RoomErrorCode.ROOM_ALREADY_JOINED
    kind = ErrorKind.CONFLICT
    detail = "이미 입장한 객실입니다."


class RoomFullError(DomainError):
    code = RoomErrorCode.ROOM_FULL
    kind = ErrorKind.CONFLICT
    detail = "객실에 빈자리가 없습니다."


class RoomNotWaitingError(DomainError):
    code = RoomErrorCode.ROOM_NOT_WAITING
    kind = ErrorKind.CONFLICT
    detail = "대기 중인 객실에서만 가능합니다."


class RoomNotReadyError(DomainError):
    code = RoomErrorCode.ROOM_NOT_READY
    kind = ErrorKind.CONFLICT
    detail = "게임 시작 조건을 확인해 주세요."

    def __init__(self, requirement: str | None = None):
        if requirement:
            self.detail = requirement
        super().__init__()


class RoomNotFoundError(DomainError):
    code = RoomErrorCode.ROOM_NOT_FOUND
    kind = ErrorKind.MISSING
    detail = "객실을 찾을 수 없습니다."


class RoomVersionConflictError(DomainError):
    code = RoomErrorCode.ROOM_VERSION_CONFLICT
    kind = ErrorKind.CONFLICT
    detail = "객실 상태가 바뀌었습니다. 다시 조회해 주세요."


class RoomUnavailableError(DomainError):
    code = RoomErrorCode.ROOM_UNAVAILABLE
    kind = ErrorKind.MISSING
    detail = "빠른 입장이 가능한 객실이 없습니다."


class RoomMemberUnavailableError(DomainError):
    code = RoomErrorCode.ROOM_MEMBER_UNAVAILABLE
    kind = ErrorKind.CONFLICT
    detail = "객실 참가자의 프로필을 확인할 수 없습니다."
