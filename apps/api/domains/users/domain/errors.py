from domains.errors import DomainError, ErrorCode, ErrorKind


class UserErrorCode(ErrorCode):
    USER_INVALID_DISPLAY_NAME = "USER_INVALID_DISPLAY_NAME"
    USER_NOT_FOUND = "USER_NOT_FOUND"
    USER_SESSION_REQUIRED = "USER_SESSION_REQUIRED"
    USER_DELETED = "USER_DELETED"


class InvalidDisplayNameError(DomainError):
    code = UserErrorCode.USER_INVALID_DISPLAY_NAME
    kind = ErrorKind.INVALID
    detail = "표시 이름을 입력해 주세요."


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
