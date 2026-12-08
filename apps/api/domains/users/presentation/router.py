from fastapi import APIRouter, HTTPException

from bootstrap.users import UserRepositoryDependency
from domains.users.domain.user import User

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/{user_id}")
def get_user(user_id: str, repository: UserRepositoryDependency) -> User:
    user = repository.find_by_id(user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="사용자를 찾을 수 없습니다.")
    return user
