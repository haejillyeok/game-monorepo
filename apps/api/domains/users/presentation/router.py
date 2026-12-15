from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, ConfigDict

from bootstrap.auth import CurrentUser
from bootstrap.responses import SuccessResponse, error_responses
from bootstrap.users import GuestTokensDependency, UserServiceDependency
from domains.users.domain.errors import UserNotFoundError
from domains.users.infrastructure.guest_tokens import SESSION_SECONDS

router = APIRouter(prefix="/users", tags=["users"], responses=error_responses(422, 500))
protected_router = APIRouter(prefix="/users", tags=["users"], responses=error_responses(422, 500))


class CreateUserRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    public_id: str
    display_name: str
    tag: str


def set_guest_cookie(request: Request, response: Response, token: str) -> None:
    is_local = request.url.hostname in {"localhost", "127.0.0.1", "::1"}
    secure = request.url.scheme == "https" or not is_local

    response.headers["Cache-Control"] = "no-store"
    response.set_cookie(
        "guest_session",
        token,
        max_age=SESSION_SECONDS,
        path="/api",
        httponly=True,
        samesite="lax",
        secure=secure,
    )


@router.post("", status_code=201, responses=error_responses(409))
def create_user(
    service: UserServiceDependency,
    tokens: GuestTokensDependency,
    request: Request,
    response: Response,
    body: CreateUserRequest | None = None,
) -> SuccessResponse[UserResponse]:
    user = service.create_guest()
    token = tokens.issue(user.id)

    set_guest_cookie(request, response, token)

    return SuccessResponse(data=UserResponse.model_validate(user))


@protected_router.get("/me", responses=error_responses(401))
def get_me(user: CurrentUser, response: Response) -> SuccessResponse[UserResponse]:
    response.headers["Cache-Control"] = "no-store"

    return SuccessResponse(data=UserResponse.model_validate(user))


@router.get("/{public_id}", responses=error_responses(404))
def get_user(public_id: str, service: UserServiceDependency) -> SuccessResponse[UserResponse]:
    user = service.find_by_public_id(public_id)

    if user is None:
        raise UserNotFoundError()

    return SuccessResponse(data=UserResponse.model_validate(user))
