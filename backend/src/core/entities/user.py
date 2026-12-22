from pydantic import Field

from .base import Entity, TimestampMixin


class User(Entity, TimestampMixin):
    """Пользователь приложения."""

    email: str = Field(description="Адрес электронной почты")
    password_hash: str = Field(description="Хеш пароля (Argon2)")
    token_version: int = Field(default=0, description="Версия refresh-токенов; увеличение отзывает выданные")
