from domains.errors import DomainError, ErrorCode, ErrorKind


class UserErrorCode(ErrorCode):
    USER_INVALID_DISPLAY_NAME = "USER_INVALID_DISPLAY_NAME"
    USER_NOT_FOUND = "USER_NOT_FOUND"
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
