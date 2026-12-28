from datetime import datetime
from uuid import UUID

from pydantic import ConfigDict, Field, field_validator

from core.entities import MAX_EXPENSE_POSITIONS, normalize_tags

from ..baseschema import BaseSchema, Money
from .expense_position import ExpensePositionInput, ExpensePositionOut, ExpensePositionUpdate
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


class _TransactionInput(BaseSchema):
    """Данные для создания или изменения расхода."""

    model_config = ConfigDict(extra="forbid")

    wallet_id: UUID = Field(description="Идентификатор кошелька списания")
    category_id: UUID = Field(description="Идентификатор категории расхода")
    amount: Money = Field(gt=0, description="Сумма расхода в валюте кошелька, строка-десятичное")
    auto_topup_amount: Money | None = Field(
        default=None,
        gt=0,
        description="Сумма автопополнения в валюте воркспейса, строка-десятичное; без значения — без автопополнения",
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


class TransactionCreate(_TransactionInput):
    """Данные для создания расхода."""

    positions: list[ExpensePositionInput] = Field(
        default_factory=list, max_length=MAX_EXPENSE_POSITIONS, description="Позиции нового расхода в порядке ввода"
    )


class TransactionUpdate(_TransactionInput):
    """Данные для замены расхода."""

    positions: list[ExpensePositionUpdate] = Field(
        default_factory=list,
        max_length=MAX_EXPENSE_POSITIONS,
        description="Полный список позиций в новом порядке; при пропуске поля позиции сохраняются",
    )


class TransactionLegOut(BaseSchema):
    """Сумма операции в одной валюте."""

    currency_id: UUID = Field(description="Идентификатор валюты")
    amount: Money = Field(description="Сумма в этой валюте, строка-десятичное")


class TransactionOut(BaseSchema):
    """Расход из кошелька."""

    id: UUID = Field(description="Идентификатор расхода")
    wallet_id: UUID = Field(description="Идентификатор кошелька списания")
    category_id: UUID = Field(description="Идентификатор категории расхода")
    legs: list[TransactionLegOut] = Field(description="Суммы расхода по валютам")
    occurred_at: datetime = Field(description="Локальные дата и время операции без часового пояса")
    exclude_from_analytics: bool = Field(description="Операция исключена из аналитики")
    comment: str | None = Field(description="Комментарий; null, если не задан")
    tags: list[str] = Field(default_factory=list, description="Теги операции")
    created_at: datetime = Field(description="Момент создания в UTC")
    updated_at: datetime | None = Field(description="Момент последнего изменения в UTC; null, если не изменялась")
    auto_topup_amount: Money | None = Field(
        default=None, description="Сумма связанного автопополнения в валюте воркспейса, строка-десятичное"
    )
    workspace_amount: WorkspaceAmount | None = Field(
        default=None, description="Эквивалент суммы в валюте воркспейса, строка-десятичное; null, если не определён"
    )
    files: list[FileAttachmentOut] = Field(default_factory=list, description="Прикреплённые файлы")
    positions: list[ExpensePositionOut] = Field(description="Позиции расхода в порядке ввода")


class TransactionListParams(PageParams):
    """`PageParams` с фильтрами списка операций.

    FastAPI разворачивает Pydantic-модель в отдельные query-параметры только когда она — единственный
    query-параметр обработчика, поэтому фильтры включены в саму модель пагинации (см. `CategoryListParams`).
    """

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
