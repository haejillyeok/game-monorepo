from dataclasses import dataclass
from hashlib import sha256
from threading import Lock
from time import time

import jwt

from domains.users.domain.errors import GuestSessionRequiredError
from domains.users.domain.user import FIRST_USER_ID, MAX_USER_ID

SESSION_SECONDS = 7 * 24 * 60 * 60
MAX_VERIFIED = 128


@dataclass(frozen=True)
class GuestSession:
    user_id: int
    expires_at: int


class GuestTokens:
    def __init__(self, key: str):
        self._key = key
        self._verified: dict[bytes, tuple[int, GuestSession]] = {}
        self._lock = Lock()

    def issue(self, user_id: int) -> str:
        now = int(time())
        claims = {"sub": str(user_id), "iat": now, "exp": now + SESSION_SECONDS}

        return jwt.encode(claims, self._key, algorithm="HS256")

    def verify(self, token: str | None) -> GuestSession:
        if not token:
            raise GuestSessionRequiredError()

        # 서명까지 포함한 쿠키 전체가 같은 경우만 재사용한다. 원문은 저장하지 않는다.
        fingerprint = None
        if type(token) is str and token.isascii() and len(token) <= 512:
            fingerprint = sha256(token.encode("ascii")).digest()
            with self._lock:
                verified = self._verified.get(fingerprint)
            if verified is not None:
                issued_at, session = verified
                if not issued_at <= time() < session.expires_at:
                    raise GuestSessionRequiredError()
                return session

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

        session = GuestSession(user_id, claims["exp"])
        # 추가 클레임이 있으면 매번 PyJWT가 전체 정책을 확인한다.
        if fingerprint is not None and claims.keys() == {"sub", "iat", "exp"}:
            with self._lock:
                if len(self._verified) >= MAX_VERIFIED:
                    del self._verified[next(iter(self._verified))]
                self._verified[fingerprint] = claims["iat"], session
        return session
