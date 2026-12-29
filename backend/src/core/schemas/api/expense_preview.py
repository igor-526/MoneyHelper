from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import ConfigDict, Field, field_validator

from core.entities import MAX_EXPENSE_POSITIONS, ExpensePreviewJobError, ExpensePreviewJobStatus

from ..baseschema import BaseSchema, Money, PositiveMoney
from .expense_position import ExpensePositionCompatibleInput, ExpensePreviewPosition


class ExpensePreviewItem(BaseSchema):
    """Предложенный расход по одной категории в блоке предпросмотра."""

    category_id: UUID = Field(description="Идентификатор категории расхода")
    amount: Money = Field(description="Сумма расхода в валюте кошелька, строка-десятичное; 0 — нужно указать вручную")
    auto_topup_amount: Money | None = Field(
        default=None, description="Доля автопополнения в валюте воркспейса, строка-десятичное"
    )
    comment: str | None = Field(default=None, description="Комментарий, сохранённый в прежних результатах")
    positions: list[ExpensePreviewPosition] = Field(
        default_factory=list, description="Распознанные позиции в порядке появления на чеках"
    )


class ExpensePreviewJobCreated(BaseSchema):
    """Созданная задача AI-распознавания расходов."""

    job_id: UUID = Field(description="Идентификатор задачи распознавания")


class ExpensePreviewJobState(ExpensePreviewJobCreated):
    """Состояние задачи AI-распознавания расходов."""

    job_type: Literal["photo", "qr"] = Field(description="Источник данных чека")
    status: ExpensePreviewJobStatus = Field(description="Статус задачи: в очереди, выполняется, готова или с ошибкой")
    error_code: ExpensePreviewJobError | None = Field(
        default=None, description="Код ошибки задачи; null, если ошибки нет"
    )
    created_at: datetime = Field(description="Момент создания задачи в UTC")
    wallet_id: UUID | None = Field(description="Кошелёк списания из запроса; null, если не сохранён")
    wallet_amount: PositiveMoney | None = Field(
        description="Сумма списания в валюте кошелька из запроса, строка-десятичное; null, если не указана"
    )
    comment: str | None = Field(description="Комментарий для ИИ из запроса; null, если не указан")
    refine_error_code: ExpensePreviewJobError | None = Field(
        description="Код ошибки последней доработки; null, если доработка не выполнялась или прошла успешно"
    )


class ExpensePreviewJobRequest(BaseSchema):
    """Параметры AI-распознавания расходов без файлов."""

    wallet_id: UUID = Field(description="Идентификатор кошелька списания")
    category_ids: list[UUID] = Field(
        default_factory=list, description="Допустимые категории расходов; пусто — все категории расходов воркспейса"
    )
    wallet_amount: PositiveMoney | None = Field(
        default=None,
        description="Фактическая сумма списания в валюте кошелька, строка-десятичное; распределяется по расходам",
    )
    auto_topup_amount: PositiveMoney | None = Field(
        default=None,
        exclude_if=lambda amount: amount is None,
        description="Сумма автопополнения в валюте воркспейса, строка-десятичное; распределяется по расходам",
    )
    comment: str | None = Field(
        default=None,
        max_length=1000,
        exclude_if=lambda comment: comment is None,
        description="Пожелание пользователя для ИИ, например «молоко в еду»; пустое значение сохраняется как null",
    )

    @field_validator("comment")
    @classmethod
    def strip_comment(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None


class ExpensePreviewRefine(BaseSchema):
    """Замечание пользователя для доработки готового результата распознавания."""

    model_config = ConfigDict(extra="forbid")

    comment: str = Field(min_length=1, max_length=1000, description="Что исправить или доработать в результате")

    @field_validator("comment")
    @classmethod
    def strip_comment(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("comment не может быть пустым")
        return stripped


class ExpensePreviewInput(ExpensePreviewJobRequest):
    """Запрос на AI-распознавание расходов по файлам чеков."""

    model_config = ConfigDict(extra="forbid")

    file_ids: list[UUID] = Field(min_length=1, max_length=3, description="Загруженные файлы чеков, от 1 до 3")


class ExpensePreviewBlock(BaseSchema):
    """Блок предпросмотра: распознанные чеки с одной датой и валютой."""

    id: str = Field(description="Идентификатор блока внутри результата")
    occurred_at: date | None = Field(description="Дата чеков; null, если не распознана")
    currency: str = Field(description="Буквенный код валюты чеков")
    receipt_total: Money = Field(description="Итог чеков блока в их валюте, строка-десятичное")
    items: list[ExpensePreviewItem] = Field(description="Предложенные расходы по категориям")
    needs_wallet_amount: bool = Field(description="Нужно вручную указать сумму блока в валюте кошелька")


class ExpensePreviewOut(BaseSchema):
    """Результат AI-распознавания расходов для проверки перед подтверждением."""

    wallet_id: UUID = Field(description="Идентификатор кошелька списания")
    wallet_amount: PositiveMoney | None = Field(
        description="Сумма списания в валюте кошелька из запроса, строка-десятичное; null, если не указана"
    )
    currency: str = Field(description="Буквенный код валюты кошелька")
    blocks: list[ExpensePreviewBlock] = Field(description="Блоки распознанных расходов")
    warnings: list[str] = Field(description="Предупреждения для пользователя о качестве распознавания")
    auto_topup_amount: PositiveMoney | None = Field(
        default=None, description="Сумма автопополнения в валюте воркспейса из запроса, строка-десятичное"
    )
    auto_topup_currency: str | None = Field(
        default=None, description="Буквенный код валюты автопополнения; null без автопополнения"
    )


class ExpensePreviewConfirmItem(BaseSchema):
    """Подтверждённый расход блока."""

    model_config = ConfigDict(extra="forbid")

    category_id: UUID = Field(description="Идентификатор категории расхода")
    amount: PositiveMoney = Field(description="Сумма расхода в валюте кошелька, строка-десятичное")
    auto_topup_amount: PositiveMoney | None = Field(
        default=None,
        exclude_if=lambda amount: amount is None,
        description="Сумма автопополнения в валюте воркспейса, строка-десятичное",
    )
    comment: str | None = Field(default=None, max_length=1000, description="Комментарий к расходу")
    positions: list[ExpensePositionCompatibleInput] = Field(
        default_factory=list,
        max_length=MAX_EXPENSE_POSITIONS,
        exclude_if=lambda positions: not positions,
        description="Проверенные позиции расхода в порядке ввода",
    )


class ExpensePreviewConfirmBlock(BaseSchema):
    """Подтверждённый блок предпросмотра."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=100, description="Идентификатор блока из результата предпросмотра")
    occurred_at: date = Field(description="Дата расходов блока")
    wallet_amount: PositiveMoney = Field(
        description="Сумма блока в валюте кошелька, строка-десятичное; равна сумме расходов блока"
    )
    items: list[ExpensePreviewConfirmItem] = Field(
        min_length=1, description="Расходы блока, не более одного на категорию"
    )


class ExpensePreviewConfirm(BaseSchema):
    """Запрос на подтверждение результата AI-распознавания и создание расходов."""

    model_config = ConfigDict(extra="forbid")

    blocks: list[ExpensePreviewConfirmBlock] = Field(min_length=1, description="Все блоки предпросмотра")
