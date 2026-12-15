from domains.errors import DomainError, ErrorCode, ErrorKind


class UserErrorCode(ErrorCode):
    USER_TAG_UNAVAILABLE = "USER_TAG_UNAVAILABLE"
    USER_INVALID_PUBLIC_ID = "USER_INVALID_PUBLIC_ID"
    USER_INVALID_DISPLAY_NAME = "USER_INVALID_DISPLAY_NAME"
    USER_NOT_FOUND = "USER_NOT_FOUND"
    USER_SESSION_REQUIRED = "USER_SESSION_REQUIRED"
    USER_IN_ROOM = "USER_IN_ROOM"
    USER_DELETED = "USER_DELETED"


class InvalidDisplayNameError(DomainError):
    code = UserErrorCode.USER_INVALID_DISPLAY_NAME
    kind = ErrorKind.INVALID
    detail = "닉네임을 입력해 주세요. #과 /는 사용할 수 없습니다."


class UserNotFoundError(DomainError):
    code = UserErrorCode.USER_NOT_FOUND
    kind = ErrorKind.MISSING
    detail = "사용자를 찾을 수 없습니다."


class UserDeletedError(DomainError):
    code = UserErrorCode.USER_DELETED
    kind = ErrorKind.CONFLICT
    detail = "삭제된 사용자입니다."


class GuestSessionRequiredError(DomainError):
    code = UserErrorCode.USER_SESSION_REQUIRED
    kind = ErrorKind.UNAUTHENTICATED
    detail = "유효한 게스트 세션이 필요합니다."


class InvalidPublicIdError(DomainError):
    code = UserErrorCode.USER_INVALID_PUBLIC_ID
    kind = ErrorKind.INVALID
    detail = "닉네임#A1B2C3 형식으로 입력해 주세요."


class TagUnavailableError(DomainError):
    code = UserErrorCode.USER_TAG_UNAVAILABLE
    kind = ErrorKind.CONFLICT
    detail = "태그를 발급하지 못했습니다. 다시 시도해 주세요."


class UserInRoomError(DomainError):
    code = UserErrorCode.USER_IN_ROOM
    kind = ErrorKind.CONFLICT
    detail = "모든 객실에서 퇴장한 뒤 계정을 삭제해 주세요."
