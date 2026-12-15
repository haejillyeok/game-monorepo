from time import time

import jwt

from domains.users.domain.errors import GuestSessionRequiredError

SESSION_SECONDS = 7 * 24 * 60 * 60


class GuestTokens:
    def __init__(self, key: str):
        self._key = key

    def issue(self, user_id: str) -> str:
        now = int(time())
        claims = {"sub": user_id, "iat": now, "exp": now + SESSION_SECONDS}

        return jwt.encode(claims, self._key, algorithm="HS256")

    def verify(self, token: str) -> str:
        try:
            claims = jwt.decode(
                token, self._key, algorithms=["HS256"],
                options={"require": ["sub", "iat", "exp"]},
            )
        except jwt.InvalidTokenError as exc:
            raise GuestSessionRequiredError() from exc

        return claims["sub"]
