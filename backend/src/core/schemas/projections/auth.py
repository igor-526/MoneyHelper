from uuid import UUID

from pydantic import Field

from ..baseschema import BaseSchema


class TokenPair(BaseSchema):
    """Пара выпущенных JWT: access и refresh."""

    access_token: str = Field(description="Короткоживущий access-токен")
    refresh_token: str = Field(description="Долгоживущий refresh-токен")


class AccessClaims(BaseSchema):
    """Проверенные утверждения access-токена."""

    user_id: UUID = Field(description="Идентификатор пользователя")


class RefreshClaims(BaseSchema):
    """Проверенные утверждения refresh-токена."""

    user_id: UUID = Field(description="Идентификатор пользователя")
    version: int = Field(description="Версия токенов пользователя на момент выпуска")
