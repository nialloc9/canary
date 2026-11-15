import time
import uuid
from datetime import datetime, timezone
from dataclasses import dataclass

import jwt


class InvalidTokenError(Exception):
    pass


@dataclass(frozen=True)
class TokenClaims:
    user_id: uuid.UUID
    account_id: uuid.UUID
    jti: str
    expires_at: datetime


class JWTService:
    ALGORITHM = "HS256"

    def __init__(self, secret: str, expires_in: int) -> None:
        self._secret = secret
        self._expires_in = expires_in

    @property
    def expires_in(self) -> int:
        return self._expires_in

    def issue(self, user_id: uuid.UUID, account_id: uuid.UUID) -> str:
        now = int(time.time())
        payload = {
            "sub": str(user_id),
            "acc": str(account_id),
            "jti": uuid.uuid4().hex,
            "iat": now,
            "exp": now + self._expires_in,
        }
        return jwt.encode(payload, self._secret, algorithm=self.ALGORITHM)

    def decode(self, token: str) -> TokenClaims:
        try:
            payload = jwt.decode(
                token,
                self._secret,
                algorithms=[self.ALGORITHM],
                options={"require": ["sub", "acc", "jti", "iat", "exp"]},
            )
            return TokenClaims(
                user_id=uuid.UUID(payload["sub"]),
                account_id=uuid.UUID(payload["acc"]),
                jti=payload["jti"],
                expires_at=datetime.fromtimestamp(payload["exp"], tz=timezone.utc),
            )
        except (jwt.PyJWTError, ValueError) as exc:
            raise InvalidTokenError("Invalid or expired token") from exc
