from time import time

import jwt

from domains.users.domain.errors import GuestSessionRequiredError
from domains.users.domain.user import FIRST_USER_ID, MAX_USER_ID

SESSION_SECONDS = 7 * 24 * 60 * 60


class GuestTokens:
    def __init__(self, key: str):
        self._key = key

    def issue(self, user_id: int) -> str:
        now = int(time())
        claims = {"sub": str(user_id), "iat": now, "exp": now + SESSION_SECONDS}

        return jwt.encode(claims, self._key, algorithm="HS256")

    def verify(self, token: str) -> int:
        try:
            claims = jwt.decode(
                token, self._key, algorithms=["HS256"],
                options={"require": ["sub", "iat", "exp"]},
            )
        except jwt.InvalidTokenError as exc:
            raise GuestSessionRequiredError() from exc

        subject = claims["sub"]
        if not (isinstance(subject, str) and 8 <= len(subject) <= 19
                and subject.isascii() and subject.isdecimal() and not subject.startswith("0")):
            raise GuestSessionRequiredError()

        user_id = int(subject)
        if not FIRST_USER_ID <= user_id <= MAX_USER_ID:
            raise GuestSessionRequiredError()
        return user_id
