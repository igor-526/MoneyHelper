from typing import Protocol
from uuid import UUID

from core.schemas import RefreshClaims


class PasswordHasherProtocol(Protocol):
    async def hash(self, password: str) -> str:
        """Хеширует пароль. Выполняется вне event loop."""
        ...

    async def verify(self, password: str, password_hash: str) -> bool:
        """Сверяет пароль с хешем. Выполняется вне event loop."""
        ...


class TokenIssuerProtocol(Protocol):
    def issue_access(self, user_id: UUID) -> str: ...

    def issue_refresh(self, user_id: UUID, version: int) -> str: ...


class RefreshTokenVerifierProtocol(Protocol):
    def verify_refresh(self, token: str) -> RefreshClaims:
        """Бросает AuthenticationError, если токен недействителен, чужого типа или просрочен."""
        ...
