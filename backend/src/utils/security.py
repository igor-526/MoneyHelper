import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import jwt
from argon2 import PasswordHasher as Argon2PasswordHasher_
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from core.exceptions import AuthenticationError
from core.schemas import AccessClaims, RefreshClaims

# Алгоритм подписи зафиксирован (не читается из настроек и не принимается из токена) — это закрывает атаку
# подмены алгоритма (например, на `none`).
ALGORITHM = "HS256"
ACCESS_TOKEN_TYPE = "access"
REFRESH_TOKEN_TYPE = "refresh"
_INVALID_TOKEN_MESSAGE = "Недействительный или просроченный токен"


class Argon2PasswordHasher:
    """argon2id; хеширование и проверка выполняются вне event loop (`asyncio.to_thread`)."""

    def __init__(self) -> None:
        self._hasher = Argon2PasswordHasher_()

    async def hash(self, password: str) -> str:
        return await asyncio.to_thread(self._hasher.hash, password)

    async def verify(self, password: str, password_hash: str) -> bool:
        def _verify() -> bool:
            try:
                return self._hasher.verify(password_hash, password)
            except VerifyMismatchError, VerificationError, InvalidHashError:
                return False

        return await asyncio.to_thread(_verify)


class JwtTokenService:
    """PyJWT, HS256; токены нигде не сохраняются."""

    def __init__(self, secret: str, access_ttl: timedelta, refresh_ttl: timedelta) -> None:
        self._secret = secret
        self._access_ttl = access_ttl
        self._refresh_ttl = refresh_ttl

    def issue_access(self, user_id: UUID) -> str:
        return self._encode({"sub": str(user_id), "token_type": ACCESS_TOKEN_TYPE}, self._access_ttl)

    def issue_refresh(self, user_id: UUID, version: int) -> str:
        claims = {"sub": str(user_id), "token_type": REFRESH_TOKEN_TYPE, "ver": version}
        return self._encode(claims, self._refresh_ttl)

    def verify_access(self, token: str) -> AccessClaims:
        payload = self._decode(token, expected_type=ACCESS_TOKEN_TYPE)
        return AccessClaims(user_id=UUID(payload["sub"]))

    def verify_refresh(self, token: str) -> RefreshClaims:
        payload = self._decode(token, expected_type=REFRESH_TOKEN_TYPE)
        version = payload.get("ver")
        if not isinstance(version, int):
            raise AuthenticationError(_INVALID_TOKEN_MESSAGE)
        return RefreshClaims(user_id=UUID(payload["sub"]), version=version)

    def _encode(self, claims: dict[str, Any], ttl: timedelta) -> str:
        now = datetime.now(UTC)
        payload = {**claims, "iat": int(now.timestamp()), "exp": int((now + ttl).timestamp())}
        return jwt.encode(payload, self._secret, algorithm=ALGORITHM)

    def _decode(self, token: str, *, expected_type: str) -> dict[str, Any]:
        try:
            payload: dict[str, Any] = jwt.decode(
                token,
                self._secret,
                algorithms=[ALGORITHM],
                # Срок проверяем сами ниже, поэтому verify_exp отключён.
                options={"verify_exp": False, "require": ["sub", "token_type", "iat", "exp"]},
            )
        except jwt.InvalidTokenError as exc:
            raise AuthenticationError(_INVALID_TOKEN_MESSAGE) from exc

        if payload.get("token_type") != expected_type:
            raise AuthenticationError(_INVALID_TOKEN_MESSAGE)

        sub = payload.get("sub")
        if not isinstance(sub, str):
            raise AuthenticationError(_INVALID_TOKEN_MESSAGE)
        try:
            UUID(sub)
        except ValueError as exc:
            raise AuthenticationError(_INVALID_TOKEN_MESSAGE) from exc

        exp = payload.get("exp")
        if not isinstance(exp, int) or exp <= int(datetime.now(UTC).timestamp()):
            raise AuthenticationError(_INVALID_TOKEN_MESSAGE)

        return payload
