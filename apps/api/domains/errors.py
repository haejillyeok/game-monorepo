from enum import StrEnum, auto


class ErrorCode(StrEnum):
    """공통 코드와 도메인별 코드의 기반 타입."""


class CommonErrorCode(ErrorCode):
    INVALID_REQUEST = "INVALID_REQUEST"
    ROUTE_NOT_FOUND = "ROUTE_NOT_FOUND"
    METHOD_NOT_ALLOWED = "METHOD_NOT_ALLOWED"
    HTTP_ERROR = "HTTP_ERROR"
    INTERNAL_ERROR = "INTERNAL_ERROR"


class ErrorKind(StrEnum):
    UNAUTHENTICATED = auto()
    INVALID = auto()
    MISSING = auto()
    CONFLICT = auto()


class DomainError(Exception):
    code: ErrorCode
    kind: ErrorKind
    detail: str

    def __init_subclass__(cls) -> None:
        super().__init_subclass__()
        if not isinstance(getattr(cls, "code", None), ErrorCode):
            raise TypeError(f"{cls.__name__}.code에 ErrorCode가 필요합니다.")
        if not isinstance(getattr(cls, "kind", None), ErrorKind):
            raise TypeError(f"{cls.__name__}.kind에 ErrorKind가 필요합니다.")
        if not isinstance(getattr(cls, "detail", None), str) or not cls.detail.strip():
            raise TypeError(f"{cls.__name__}.detail에 안내 문구가 필요합니다.")

    def __init__(self) -> None:
        super().__init__(self.detail)
