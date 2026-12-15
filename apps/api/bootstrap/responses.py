from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel
from starlette.exceptions import HTTPException

from domains.errors import CommonErrorCode, DomainError, ErrorKind
from domains.users.domain.errors import UserErrorCode

PublicErrorCode = CommonErrorCode | UserErrorCode


class SuccessResponse[T](BaseModel):
    data: T


class ErrorDetail(BaseModel):
    code: PublicErrorCode
    detail: str
    fields: list[str] | None = None


class ErrorResponse(BaseModel):
    error: ErrorDetail


STATUS_BY_KIND = {
    ErrorKind.INVALID: 422,
    ErrorKind.MISSING: 404,
    ErrorKind.CONFLICT: 409,
}


def error_responses(*statuses: int) -> dict:
    return {status: {"model": ErrorResponse} for status in statuses}


def failure(
    request: Request,
    exc: Exception,
    status: int, code: PublicErrorCode, detail: str, fields: list[str] | None = None
) -> JSONResponse:
    body = ErrorResponse(error=ErrorDetail(code=code, detail=detail, fields=fields))
    return JSONResponse(body.model_dump(mode="json", exclude_none=True), status_code=status)


def invalid_request_response(
    request: Request, exc: Exception, fields: list[str] | None = None
) -> JSONResponse:
    return failure(
        request, exc, 422, CommonErrorCode.INVALID_REQUEST, "요청 형식을 확인해 주세요.", fields
    )


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def domain_error(request: Request, exc: DomainError):
        if not isinstance(exc.code, PublicErrorCode):
            raise TypeError("공개 오류 코드 목록에 등록되지 않은 코드입니다.") from exc
        return failure(request, exc, STATUS_BY_KIND[exc.kind], exc.code, exc.detail)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError):
        fields = [
            ".".join(map(str, error["loc"]))
            for error in exc.errors()
            if error["type"] != "json_invalid" and len(error["loc"]) > 1
        ]
        return invalid_request_response(request, exc, fields or None)

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        if exc.status_code == 400 and isinstance(exc.__cause__, UnicodeDecodeError):
            return invalid_request_response(request, exc)
        if exc.status_code in (204, 205, 304) or exc.status_code < 200:
            return Response(status_code=exc.status_code, headers=exc.headers)
        code, detail = {
            404: (CommonErrorCode.ROUTE_NOT_FOUND, "요청한 경로를 찾을 수 없습니다."),
            405: (CommonErrorCode.METHOD_NOT_ALLOWED, "허용되지 않은 요청 방식입니다."),
        }.get(exc.status_code, (CommonErrorCode.HTTP_ERROR, "요청을 처리할 수 없습니다."))
        response = failure(request, exc, exc.status_code, code, detail)
        if exc.headers:
            response.headers.update(exc.headers)
        return response

    @app.exception_handler(Exception)
    async def unexpected_error(request: Request, exc: Exception):
        return failure(
            request, exc, 500, CommonErrorCode.INTERNAL_ERROR, "서버에서 오류가 발생했습니다."
        )
