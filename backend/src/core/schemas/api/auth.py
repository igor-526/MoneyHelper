from datetime import datetime
from uuid import UUID

from pydantic import EmailStr, Field, field_validator

from ..baseschema import BaseSchema

MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 128
MAX_EMAIL_LENGTH = 254


def _normalize_email(value: object) -> object:
    return value.strip().lower() if isinstance(value, str) else value


class RegisterRequest(BaseSchema):
    """Данные для регистрации пользователя."""

    email: EmailStr = Field(description="Email пользователя; приводится к нижнему регистру")
    password: str = Field(
        min_length=MIN_PASSWORD_LENGTH, max_length=MAX_PASSWORD_LENGTH, description="Пароль нового пользователя"
    )

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: object) -> object:
        return _normalize_email(value)

    @field_validator("email")
    @classmethod
    def validate_email_length(cls, value: str) -> str:
        if len(value) > MAX_EMAIL_LENGTH:
            raise ValueError(f"email длиннее {MAX_EMAIL_LENGTH} символов")
        return value


class LoginRequest(BaseSchema):
    """Данные для входа по email и паролю."""

    # Формат намеренно не проверяется как email: некорректный формат должен давать тот же ответ
    # «Неверный email или пароль», что и неизвестный адрес, а не отдельную ошибку валидации.
    email: str = Field(
        min_length=1, max_length=MAX_EMAIL_LENGTH, description="Email пользователя; приводится к нижнему регистру"
    )
    password: str = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH, description="Пароль пользователя")

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: object) -> object:
        return _normalize_email(value)


class ChangePasswordRequest(BaseSchema):
    """Запрос на смену пароля текущего пользователя."""

    current_password: str = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH, description="Действующий пароль")
    new_password: str = Field(
        min_length=MIN_PASSWORD_LENGTH, max_length=MAX_PASSWORD_LENGTH, description="Новый пароль"
    )


class UserOut(BaseSchema):
    """Текущий пользователь."""

    id: UUID = Field(description="Идентификатор пользователя")
    email: str = Field(description="Email пользователя")
    created_at: datetime = Field(description="Момент регистрации в UTC")
