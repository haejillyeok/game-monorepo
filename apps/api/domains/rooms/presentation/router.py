from functools import partial

from fastapi import APIRouter, Query, Request, Response
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from bootstrap.auth import CurrentUser
from bootstrap.presence import CoordinatorDependency
from bootstrap.responses import SuccessResponse, error_responses
from bootstrap.rooms import RoomQueryDependency
from bootstrap.words import WordSubmission, WordSubmissionDependency, word_submission
from domains.rooms.application.query import RoomDetail
from domains.rooms.application.repository import RoomSummary
from domains.rooms.domain.errors import RoomVersionConflictError
from domains.word_chain.rules import SubmitWord

router = APIRouter(prefix="/rooms", tags=["rooms"], responses=error_responses(401, 409, 422, 500))


class RoomRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class JoinRoomRequest(RoomRequest):
    password: str | None = None


class CreateRoomRequest(RoomRequest):
    name: str
    password: str | None = None


class ConfigureRoomRequest(RoomRequest):
    model_config = ConfigDict(json_schema_extra={"minProperties": 1})

    name: str | None = None
    password: str | None = None

    @field_validator("name", mode="before", json_schema_input_type=str)
    @classmethod
    def require_name(cls, value: object) -> object:
        if value is None:
            raise ValueError("객실 이름은 null일 수 없습니다.")
        return value

    @model_validator(mode="after")
    def require_changes(self):
        if not self.model_fields_set:
            raise ValueError("변경할 설정이 필요합니다.")
        return self


class RematchRequest(RoomRequest):
    match_id: str = Field(min_length=1, max_length=128, pattern=r"^\S+$")


@router.post("/{room_id}/rematch", status_code=204, responses=error_responses(404))
def rematch(room_id: str, body: RematchRequest, user: CurrentUser, rooms: CoordinatorDependency) -> None:
    rooms.rematch(room_id, user.id, body.match_id)


class WordRequest(RoomRequest):
    match_id: str = Field(min_length=1, max_length=128, pattern=r"^\S+$")
    turn: int = Field(ge=0, lt=32)
    request_id: str = Field(min_length=1, max_length=48, pattern=r"^[a-zA-Z0-9_-]+$")
    word: str = Field(min_length=2, max_length=32, pattern="^[가-힣]+$")


async def apply_word(room_id: str, body: WordRequest, submission: WordSubmission, confirmed=None):
    def action(received_at: float) -> SubmitWord:
        return SubmitWord(body.match_id, submission.identity.user_id, received_at, body.request_id, body.turn, body.word)

    if not await submission.submit(room_id, action, confirmed=confirmed):
        raise RoomVersionConflictError()


class WordResponse(Response):
    def __init__(self, request: Request, body: WordRequest):
        super().__init__(status_code=204)
        self.request = request
        self.word = body

    async def __call__(self, scope, receive, send):
        confirmed = partial(super().__call__, scope, receive, send)
        with word_submission(self.request) as submission:
            await apply_word(self.request.path_params["room_id"], self.word, submission, confirmed)


class WordRoute(APIRoute):
    def get_route_handler(self):
        default = super().get_route_handler()

        async def handle(request: Request) -> Response:
            # 일반 JSON 제출만 고정된 의존성을 직접 조립한다. 검증 오류 응답은 FastAPI에 맡긴다.
            if (request.headers.get("content-type") != "application/json"
                    or request.app.dependency_overrides or self.dependencies):
                return await default(request)
            try:
                body = WordRequest.model_validate_json(await request.body())
            except ValidationError:
                return await default(request)

            return WordResponse(request, body)

        return handle


async def submit_word(
    room_id: str, body: WordRequest, submission: WordSubmissionDependency,
) -> None:
    await apply_word(room_id, body, submission)


def register_word_route(target: APIRouter, prefix: str):
    # 단어 제출은 중첩 라우터마다 같은 경로를 다시 찾지 않도록 한 번에 등록한다.
    target.add_api_route(
        prefix + "/rooms/{room_id}/words", submit_word, methods=["POST"], status_code=204,
        tags=["rooms"], responses=error_responses(401, 404, 409, 422, 500), route_class_override=WordRoute,
    )


class ReadyRequest(RoomRequest):
    ready: bool


@router.post("", status_code=201)
def create_room(
    body: CreateRoomRequest, user: CurrentUser, rooms: CoordinatorDependency,
) -> SuccessResponse[RoomDetail]:
    room = rooms.create(body.name, user.id, body.password)

    return SuccessResponse(data=RoomDetail.from_room(room, {user.id: user}))


@router.get("")
def list_rooms(
    user: CurrentUser, query: RoomQueryDependency, response: Response, q: str = "",
    include_playing: bool = False,
    limit: int = Query(30, ge=1, le=100), offset: int = Query(0, ge=0, le=2**63 - 1),
) -> SuccessResponse[list[RoomSummary]]:
    response.headers["Cache-Control"] = "no-store"
    return SuccessResponse(data=query.search(user.id, q, limit, offset, include_playing))


@router.post("/quick-join", responses=error_responses(404))
def quick_join(
    user: CurrentUser, rooms: CoordinatorDependency,
) -> SuccessResponse[str]:
    return SuccessResponse(data=rooms.quick_join(user.id))


@router.get("/{room_id}", responses=error_responses(404))
def get_room(
    room_id: str, user: CurrentUser, query: RoomQueryDependency, response: Response,
) -> SuccessResponse[RoomDetail]:
    response.headers["Cache-Control"] = "no-store"
    return SuccessResponse(data=query.get_detail(room_id, user))


@router.post("/{room_id}/join", status_code=204, responses=error_responses(404))
def join_room(
    room_id: str, user: CurrentUser, rooms: CoordinatorDependency,
    body: JoinRoomRequest | None = None,
) -> None:
    rooms.join(room_id, user.id, body.password if body else None)


@router.post("/{room_id}/leave", status_code=204, responses=error_responses(404))
def leave_room(
    room_id: str, user: CurrentUser, rooms: CoordinatorDependency,
) -> None:
    rooms.leave(room_id, user.id)


@router.put("/{room_id}/ready", status_code=204, responses=error_responses(404))
def set_ready(
    room_id: str, body: ReadyRequest, user: CurrentUser, rooms: CoordinatorDependency,
) -> None:
    rooms.set_ready(room_id, user.id, body.ready)


@router.patch("/{room_id}", status_code=204, responses=error_responses(404))
def configure_room(
    room_id: str, body: ConfigureRoomRequest,
    user: CurrentUser, rooms: CoordinatorDependency,
) -> None:
    """비밀번호를 생략하면 유지하고 null을 보내면 공개 객실로 바꾼다."""
    if "password" not in body.model_fields_set:
        rooms.configure(room_id, user.id, body.name)
    else:
        rooms.configure(room_id, user.id, body.name, password=body.password)


@router.post("/{room_id}/start", status_code=204, responses=error_responses(404))
def start_room(room_id: str, user: CurrentUser, rooms: CoordinatorDependency) -> None:
    rooms.start(room_id, user.id)
