import asyncio
from collections.abc import Awaitable, Callable
from contextlib import contextmanager
from dataclasses import dataclass
from functools import partial
from time import time
from typing import Annotated

from anyio import CancelScope, CapacityLimiter, to_thread
from fastapi import Cookie, Depends, Request
from sqlalchemy.orm import Session

from bootstrap.auth import active_user
from bootstrap.database import SessionDependency
from bootstrap.rooms import get_room_service
from bootstrap.users import GuestTokensDependency, get_user_service
from domains.games.domain import PlayerAction
from domains.rooms.application.coordinator import RoomCoordinator
from domains.rooms.application.repository import RoomRecord
from domains.rooms.infrastructure.sql_repository import SQLRoomRepository
from domains.users.application.service import UserService
from domains.users.domain.errors import GuestSessionRequiredError
from domains.users.infrastructure.guest_tokens import GuestSession, GuestTokens
from storage.database import get_engine


@dataclass(frozen=True)
class WordSubmission:
    identity: GuestSession
    rooms: RoomCoordinator
    users: UserService
    write: Callable[[RoomRecord, RoomRecord], Awaitable[bool]] | None
    recovery_limit: CapacityLimiter

    def _check_expiry(self):
        if self.identity.expires_at <= time():
            raise GuestSessionRequiredError()

    def _check_active(self):
        active_user(self.users, self.identity.user_id)
        self._check_expiry()

    async def submit(
        self, room_id: str, action: Callable[[float], PlayerAction],
        *, confirmed: Callable[[], Awaitable[None]] | None = None,
    ) -> bool:
        self._check_expiry()
        if self.write is None:
            saved = await to_thread.run_sync(
                partial(self.rooms.apply_action, room_id, action, check_active=self._check_active),
            )
            if saved and confirmed is not None:
                await confirmed()
            return saved

        async def commit():
            saved = await self.rooms.apply_async_action(
                room_id, action, self._check_active, self.write, self.recovery_limit,
            )
            # 객실 잠금을 놓은 뒤 같은 작업에서 응답한다. 소켓 발송은 별도로 진행된다.
            if saved and confirmed is not None:
                await confirmed()
            return saved

        # 연결이 끊겨도 이미 접수한 입력의 저장과 결과 확인까지 요청 세션을 유지한다.
        with CancelScope(shield=True):
            task = asyncio.create_task(commit(), eager_start=True)
            try:
                return await asyncio.shield(task)
            except asyncio.CancelledError:
                await task
                raise


async def verify_submitter(
    request: Request, tokens: GuestTokensDependency, session: SessionDependency,
    guest_session: Annotated[str | None, Cookie()] = None,
) -> WordSubmission:
    return build_submission(request, tokens, session, guest_session)


def build_submission(request: Request, tokens: GuestTokens, session: Session, guest_session: str | None) -> WordSubmission:
    identity = tokens.verify(guest_session)
    rooms = RoomCoordinator(get_room_service(session), request.state.presence)
    write = None
    engine = session.get_bind()
    if engine.dialect.name == "cloudflare_d1":
        write = partial(SQLRoomRepository.update_game_async, database=engine.url.host, batch=request.state.async_batch)
    return WordSubmission(identity, rooms, get_user_service(session), write, request.state.recovery_limit)


WordSubmissionDependency = Annotated[WordSubmission, Depends(verify_submitter)]


@contextmanager
def word_submission(request: Request):
    with Session(get_engine()) as session:
        yield build_submission(request, request.state.guest_tokens, session, request.cookies.get("guest_session"))
