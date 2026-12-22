from datetime import datetime
from uuid import UUID

from pydantic import ConfigDict, Field, field_validator

from ..baseschema import BaseSchema


class WalletUpdate(BaseSchema):
    """Данные для изменения кошелька."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100, description="Название кошелька")
    icon: str = Field(description="Имя иконки Lucide в kebab-case из справочника иконок")
    currency_id: UUID = Field(description="Идентификатор валюты кошелька")

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("name не может быть пустым")
        return stripped


class WalletCreate(WalletUpdate):
    """Данные для создания кошелька в воркспейсе."""

    auto_topup_category_id: UUID | None = Field(
        default=None,
        description="Категория дохода для автопополнения в валюте воркспейса при расходе; "
        "без значения — автопополнение выключено",
    )


class WalletAttach(BaseSchema):
    """Запрос на подключение существующего кошелька к воркспейсу."""

    model_config = ConfigDict(extra="forbid")

    wallet_id: UUID = Field(description="Идентификатор подключаемого кошелька пользователя")
    auto_topup_category_id: UUID | None = Field(
        default=None,
        description="Категория дохода для автопополнения в валюте воркспейса при расходе; "
        "без значения — автопополнение выключено",
    )


class WalletOut(BaseSchema):
    """Кошелёк в контексте воркспейса."""

    id: UUID = Field(description="Идентификатор кошелька")
    name: str = Field(description="Название кошелька")
    icon: str = Field(description="Имя иконки Lucide в kebab-case")
    currency_id: UUID = Field(description="Идентификатор валюты кошелька")
    auto_topup_category_id: UUID | None = Field(
        default=None, description="Категория дохода для автопополнения в этом воркспейсе; null — выключено"
    )
    workspace_count: int = Field(ge=1, description="Число воркспейсов, к которым подключён кошелёк")
    created_at: datetime = Field(description="Момент создания в UTC")
    updated_at: datetime | None = Field(description="Момент последнего изменения в UTC; null, если не изменялся")
