from typing import Self
from uuid import UUID

from pydantic import ConfigDict, Field, model_validator

from core.entities import Currency

from ..api import ExpensePreviewJobRequest, ExpensePreviewOut
from ..baseschema import BaseSchema
from .receipt_extraction import ExtractedReceipt, ReceiptCollection, ReceiptResponseMetadata


class ExpensePreviewLimits(BaseSchema):
    """Ограничения на загрузку изображений для распознавания расходов."""

    model_config = ConfigDict(frozen=True)

    body_bytes: int = Field(description="Максимальный размер тела запроса в байтах")
    image_bytes: int = Field(description="Максимальный размер одного изображения в байтах")
    image_pixels: int = Field(description="Максимальное число пикселей в изображении")


class RecognitionImage(BaseSchema):
    """Изображение, передаваемое ИИ для распознавания."""

    model_config = ConfigDict(frozen=True)

    media_type: str = Field(description="MIME-тип изображения")
    data: bytes | None = Field(default=None, description="Содержимое изображения в режиме inline")
    url: str | None = Field(default=None, description="Предподписанная ссылка на изображение в режиме url")

    @model_validator(mode="after")
    def validate_payload(self) -> Self:
        if (self.data is None) == (self.url is None):
            raise ValueError("Нужно передать либо содержимое изображения, либо ссылку")
        return self


class RecognitionCategory(BaseSchema):
    """Категория расходов, доступная ИИ при распознавании."""

    model_config = ConfigDict(frozen=True)

    id: UUID = Field(description="Идентификатор категории")
    path: str = Field(description="Полный путь категории с учётом родительских")
    description: str | None = Field(default=None, description="Расширенное описание категории для ИИ")


class ExpensePreviewContext(BaseSchema):
    """Контекст кошелька для построения предпросмотра расходов."""

    model_config = ConfigDict(frozen=True)

    currency: Currency = Field(description="Валюта кошелька")
    auto_topup_currency: Currency | None = Field(description="Валюта автопополнения, если оно включено")
    categories: tuple[RecognitionCategory, ...] = Field(description="Доступные категории расходов")
    auto_topup_category_id: UUID | None = Field(default=None, description="Идентификатор категории автопополнения")


class ExpensePreviewJobFile(BaseSchema):
    """Файл задания распознавания расходов."""

    file_id: UUID = Field(description="Идентификатор файла")
    storage_key: str = Field(description="Ключ объекта в S3")
    content_type: str = Field(description="MIME-тип файла")
    size_bytes: int | None = Field(default=None, description="Размер файла в байтах")
    image_width: int | None = Field(default=None, description="Ширина исходного изображения")
    image_height: int | None = Field(default=None, description="Высота исходного изображения")


class ExpensePreviewJobInput(BaseSchema):
    """Входные данные фонового задания распознавания расходов."""

    qrraw: str | None = Field(default=None, description="Исходный фискальный QR")
    extracted: list[ExtractedReceipt] | None = Field(default=None, description="Проверенные данные источника")
    request: ExpensePreviewJobRequest = Field(description="Параметры запроса на распознавание")
    context: ExpensePreviewContext = Field(description="Контекст кошелька")
    files: tuple[ExpensePreviewJobFile, ...] = Field(description="Файлы для распознавания")
    previous: ReceiptCollection | None = Field(
        default=None, description="Ранее распознанные чеки при доработке результата; null при первичном распознавании"
    )
    refine_comment: str | None = Field(default=None, description="Замечание пользователя при доработке результата")


class ExpensePreviewJobResult(ExpensePreviewOut):
    """Результат фонового задания распознавания расходов."""

    auto_topup_category_id: UUID | None = Field(
        default=None, description="Идентификатор категории автопополнения на момент распознавания"
    )
    receipts: list[ExtractedReceipt] = Field(
        default_factory=list, description="Распознанные чеки, из которых построен результат; нужны для доработки"
    )


class LockedWalletSettings(BaseSchema):
    """Настройки кошелька, прочитанные с блокировкой строки до конца транзакции."""

    model_config = ConfigDict(frozen=True)

    currency: str = Field(description="Код валюты кошелька")
    workspace_currency: str = Field(description="Код валюты воркспейса")
    auto_topup_category_id: UUID | None = Field(description="Идентификатор категории автопополнения")


class ExpensePreviewFailureMetadata(BaseSchema):
    """Структурированные метаданные сбоя распознавания без содержимого чека."""

    stage: str | None = Field(default=None, description="Стадия извлечения, классификации, доработки или QR")
    file_number: int | None = Field(default=None, description="Номер файла в задании, начиная с единицы")
    batch_number: int | None = Field(default=None, description="Номер пакета позиций в стадии классификации")
    model: str | None = Field(default=None, description="Имя модели текущего запроса")
    provider: str | None = Field(default=None, description="Имя провайдера из ответа OpenRouter")
    generation_id: str | None = Field(default=None, description="Идентификатор генерации из ответа провайдера")
    http_status: int | None = Field(default=None, description="HTTP-статус ответа провайдера")
    finish_reason: str | None = Field(default=None, description="Категория завершения генерации")
    native_finish_reason: str | None = Field(default=None, description="Исходная причина завершения провайдера")
    refusal: str | None = Field(default=None, description="Категория отказа модели")
    response_bytes: int | None = Field(default=None, description="Исходная длина ответа модели в байтах")
    prompt_tokens: int | None = Field(default=None, description="Число токенов запроса")
    completion_tokens: int | None = Field(default=None, description="Число токенов ответа")
    cost: float | None = Field(default=None, description="Стоимость запроса, если провайдер её вернул")
    check: str | None = Field(default=None, description="Непройденная проверка: schema, row_id или category")
    validation: list[list[str]] | None = Field(
        default=None, description="Пути полей и безопасные сообщения валидации без значений"
    )
    expected_row_count: int | None = Field(default=None, description="Число ожидаемых идентификаторов строк")
    received_row_count: int | None = Field(default=None, description="Число полученных идентификаторов строк")
    duplicate_row_count: int | None = Field(default=None, description="Число повторяющихся идентификаторов строк")
    missing_row_count: int | None = Field(default=None, description="Число недостающих идентификаторов строк")
    invalid_category_count: int | None = Field(default=None, description="Число категорий вне допустимого списка")
    invalid_category_ids: list[str] | None = Field(
        default=None, description="Идентификаторы категорий вне допустимого списка"
    )
    file_type: str | None = Field(default=None, description="MIME-тип исходного файла")
    file_size: int | None = Field(default=None, description="Размер исходного файла в байтах")
    image_width: int | None = Field(default=None, description="Ширина исходного изображения")
    image_height: int | None = Field(default=None, description="Высота исходного изображения")
    prepared_bytes: int | None = Field(default=None, description="Размер изображения после подготовки в байтах")
    prepared_width: int | None = Field(default=None, description="Ширина изображения после подготовки")
    prepared_height: int | None = Field(default=None, description="Высота изображения после подготовки")
    position_count: int | None = Field(default=None, description="Число позиций в запросе классификации")
    category_count: int | None = Field(default=None, description="Число категорий в запросе")
    stage_duration_ms: int | None = Field(default=None, description="Длительность текущей стадии в миллисекундах")
    provider_duration_ms: int | None = Field(
        default=None, description="Длительность запроса к провайдеру в миллисекундах"
    )
    ru_maxrss: int | None = Field(default=None, description="Пик RSS процесса подготовки изображения")
    memory_limit_bytes: int | None = Field(default=None, description="Лимит памяти контейнера в байтах")


class ExpensePreviewFailureRecord(BaseSchema):
    """Запись диагностики сбоя: метаданные и обрезанный сырой ответ."""

    metadata: ExpensePreviewFailureMetadata = Field(description="Метаданные сбоя без содержимого чека")
    raw_response: str = Field(default="", description="Сырой ответ модели, обрезанный до 16 КБ")


class ExpensePreviewFailureTrace(BaseSchema):
    """Накопитель диагностики текущего прогона распознавания."""

    stage: str | None = Field(default=None, description="Текущая стадия обработки")
    file_number: int | None = Field(default=None, description="Номер текущего файла")
    batch_number: int | None = Field(default=None, description="Номер текущего пакета позиций")
    file_type: str | None = Field(default=None, description="MIME-тип текущего файла")
    file_size: int | None = Field(default=None, description="Размер текущего файла в байтах")
    image_width: int | None = Field(default=None, description="Ширина исходного изображения")
    image_height: int | None = Field(default=None, description="Высота исходного изображения")
    position_count: int | None = Field(default=None, description="Число позиций текущего запроса")
    category_count: int | None = Field(default=None, description="Число категорий текущего запроса")
    stage_started_at: float | None = Field(default=None, description="Момент начала стадии по монотонным часам")
    check: str | None = Field(default=None, description="Непройденная проверка классификации")
    expected_row_count: int | None = Field(default=None, description="Число ожидаемых идентификаторов строк")
    received_row_count: int | None = Field(default=None, description="Число полученных идентификаторов строк")
    duplicate_row_count: int | None = Field(default=None, description="Число повторяющихся идентификаторов строк")
    missing_row_count: int | None = Field(default=None, description="Число недостающих идентификаторов строк")
    invalid_category_count: int | None = Field(default=None, description="Число категорий вне допустимого списка")
    invalid_category_ids: list[str] | None = Field(
        default=None, description="Идентификаторы категорий вне допустимого списка"
    )
    response: ReceiptResponseMetadata | None = Field(
        default=None, description="Метаданные последнего ответа модели текущего вызова"
    )
    validation: list[list[str]] | None = Field(default=None, description="Пути полей и безопасные сообщения валидации")
    raw_response: str = Field(default="", description="Сырой ответ модели текущего вызова до обрезки")
