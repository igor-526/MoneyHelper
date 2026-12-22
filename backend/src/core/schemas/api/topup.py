from datetime import datetime
from uuid import UUID

from pydantic import Field, field_validator

from core.entities import normalize_tags

from ..baseschema import BaseSchema, Money
from .fields import (
    COMMENT_MAX_LENGTH,
    MAX_ATTACHED_FILES,
    OperationIds,
    TagList,
    WorkspaceAmount,
    normalize_comment_text,
    validate_local_datetime,
)
from .file import FileAttachmentOut
from .pagination import PageParams
from .transaction import TransactionLegOut


class TopupLegIn(BaseSchema):
    """Сумма пополнения в одной валюте."""

    currency_id: UUID = Field(description="Идентификатор валюты")
    amount: Money = Field(gt=0, description="Сумма в этой валюте, строка-десятичное")


class TopupCreate(BaseSchema):
    """Данные для создания или изменения пополнения."""

    wallet_id: UUID = Field(description="Идентификатор пополняемого кошелька")
    category_id: UUID = Field(description="Идентификатор категории дохода")
    legs: list[TopupLegIn] = Field(
        description="Суммы по валютам: в валюте кошелька и, если она отличается, в валюте воркспейса"
    )
    occurred_at: datetime | None = Field(
        default=None, description="Локальные дата и время операции без часового пояса; по умолчанию — текущие"
    )
    exclude_from_analytics: bool = Field(default=False, description="Исключить операцию из аналитики")
    comment: str | None = Field(
        default=None, max_length=COMMENT_MAX_LENGTH, description="Комментарий; пробелы по краям обрезаются"
    )
    tags: list[str] = Field(
        default_factory=list,
        description="Теги операции: нижний регистр, без пробелов, # и запятых, до 50 символов; не более 20",
    )
    file_ids: list[UUID] = Field(
        default_factory=list, max_length=MAX_ATTACHED_FILES, description="Прикрепляемые загруженные файлы"
    )

    @field_validator("comment")
    @classmethod
    def normalize_comment(cls, value: str | None) -> str | None:
        return normalize_comment_text(value)

    @field_validator("tags")
    @classmethod
    def validate_tags(cls, value: list[str]) -> list[str]:
        return list(normalize_tags(value))

    @field_validator("occurred_at")
    @classmethod
    def ensure_local_occurred_at(cls, value: datetime | None) -> datetime | None:
        return validate_local_datetime(value)


TopupUpdate = TopupCreate


class TopupOut(BaseSchema):
    """Пополнение кошелька."""

    id: UUID = Field(description="Идентификатор пополнения")
    wallet_id: UUID = Field(description="Идентификатор пополняемого кошелька")
    category_id: UUID = Field(description="Идентификатор категории дохода")
    legs: list[TransactionLegOut] = Field(description="Суммы пополнения по валютам")
    occurred_at: datetime = Field(description="Локальные дата и время операции без часового пояса")
    exclude_from_analytics: bool = Field(description="Операция исключена из аналитики")
    comment: str | None = Field(description="Комментарий; null, если не задан")
    tags: list[str] = Field(default_factory=list, description="Теги операции")
    created_at: datetime = Field(description="Момент создания в UTC")
    updated_at: datetime | None = Field(description="Момент последнего изменения в UTC; null, если не изменялась")
    linked_expense_id: UUID | None = Field(
        default=None, description="Расход, создавший это автопополнение; null для обычного пополнения"
    )
    workspace_amount: WorkspaceAmount | None = Field(
        default=None, description="Эквивалент суммы в валюте воркспейса, строка-десятичное; null, если не определён"
    )
    files: list[FileAttachmentOut] = Field(default_factory=list, description="Прикреплённые файлы")


class TopupListParams(PageParams):
    """`PageParams` с фильтрами списка пополнений (фильтры внутри модели — см. `TransactionListParams`)."""

    wallet_id: UUID | None = Field(default=None, description="Только операции этого кошелька")
    category_id: UUID | None = Field(default=None, description="Только операции этой категории")
    wallet_ids: OperationIds | None = Field(
        default=None, description="Только операции этих кошельков; идентификаторы через запятую"
    )
    category_ids: OperationIds | None = Field(
        default=None, description="Только операции этих категорий; идентификаторы через запятую"
    )
    comment_query: str | None = Field(
        default=None, max_length=1000, description="Подстрока для поиска в комментарии без учёта регистра"
    )
    tags: TagList | None = Field(
        default=None, description="Только операции хотя бы с одним из тегов; теги через запятую"
    )
    untagged: bool = Field(default=False, description="Включить операции без тегов")
    date_from: datetime | None = Field(
        default=None, description="Начало периода включительно: локальные дата и время без часового пояса"
    )
    date_to: datetime | None = Field(
        default=None, description="Конец периода включительно: локальные дата и время без часового пояса"
    )

    @field_validator("date_from", "date_to")
    @classmethod
    def ensure_local_range(cls, value: datetime | None) -> datetime | None:
        return validate_local_datetime(value)
