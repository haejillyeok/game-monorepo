from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict

from bootstrap.responses import SuccessResponse, error_responses
from bootstrap.users import UserRepositoryDependency
from domains.users.domain.errors import UserNotFoundError
from domains.users.domain.user import User

router = APIRouter(prefix="/users", tags=["users"], responses=error_responses(422, 500))


class CreateUserRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    display_name: str


@router.post("", status_code=201, responses=error_responses(409))
def create_user(
    body: CreateUserRequest, repository: UserRepositoryDependency
) -> SuccessResponse[UserResponse]:
    user = User.create(body.display_name)
    repository.save(user)
    return SuccessResponse(data=UserResponse.model_validate(user))


@router.get("/{user_id}", responses=error_responses(404))
def get_user(user_id: str, repository: UserRepositoryDependency) -> SuccessResponse[UserResponse]:
    user = repository.find_by_id(user_id)
    if user is None:
        raise UserNotFoundError()
    return SuccessResponse(data=UserResponse.model_validate(user))
