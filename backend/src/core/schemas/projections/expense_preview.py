from uuid import UUID

from pydantic import ConfigDict, Field

from core.entities import Currency

from ..api import ExpensePreviewJobRequest, ExpensePreviewOut
from ..baseschema import BaseSchema
from .receipt_extraction import ExtractedReceipt, ReceiptCollection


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
    data: bytes = Field(description="Содержимое изображения")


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
