from dataclasses import dataclass
from time import time

import jwt

from domains.users.domain.errors import GuestSessionRequiredError
from domains.users.domain.user import FIRST_USER_ID, MAX_USER_ID

SESSION_SECONDS = 7 * 24 * 60 * 60


@dataclass(frozen=True)
class GuestSession:
    user_id: int
    expires_at: int


class GuestTokens:
    def __init__(self, key: str):
        self._key = key

    def issue(self, user_id: int) -> str:
        now = int(time())
        claims = {"sub": str(user_id), "iat": now, "exp": now + SESSION_SECONDS}

        return jwt.encode(claims, self._key, algorithm="HS256")

    def verify(self, token: str | None) -> GuestSession:
        if not token:
            raise GuestSessionRequiredError()

        try:
            claims = jwt.decode(
                token, self._key, algorithms=["HS256"],
                options={"require": ["sub", "iat", "exp"]},
            )
        except (jwt.InvalidTokenError, TypeError, OverflowError) as exc:
            raise GuestSessionRequiredError() from exc

        subject = claims["sub"]
        if not (isinstance(subject, str) and 8 <= len(subject) <= 19
                and subject.isascii() and subject.isdecimal() and not subject.startswith("0")):
            raise GuestSessionRequiredError()

        user_id = int(subject)
        if not FIRST_USER_ID <= user_id <= MAX_USER_ID:
            raise GuestSessionRequiredError()
        if type(claims["exp"]) is not int or type(claims["iat"]) is not int:
            raise GuestSessionRequiredError()
        return GuestSession(user_id, claims["exp"])
