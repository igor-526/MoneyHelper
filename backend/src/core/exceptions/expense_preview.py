from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import ValidationError

if TYPE_CHECKING:
    from core.entities import ExpensePreviewJobError
    from core.schemas import ReceiptResponseMetadata

from .base import AppError

_VALIDATION_FIELDS = {
    "choices",
    "finish_reason",
    "message",
    "content",
    "refusal",
    "receipts",
    "positions",
    "currency",
    "occurred_at",
    "total",
    "name",
    "quantity",
    "amount",
    "category_id",
    "rows",
    "row_id",
    "unit",
    "fiscal_quantity",
    "fiscal_unit",
}
_VALIDATION_MESSAGES = {
    "json_invalid": "Некорректный JSON",
    "missing": "Обязательное поле отсутствует",
    "extra_forbidden": "Лишнее поле",
    "too_short": "Слишком мало элементов",
    "too_long": "Слишком много элементов",
    "greater_than": "Значение должно быть больше нуля",
    "greater_than_equal": "Отрицательное значение недопустимо",
    "decimal_max_digits": "Слишком много цифр в сумме",
    "decimal_max_places": "Слишком много знаков после точки",
    "decimal_whole_digits": "Слишком много знаков до точки",
    "vnd_amount": "Суммы в донгах должны быть целыми",
}


class ExpensePreviewTooLargeError(AppError):
    status_code = 413


class ExpensePreviewUnavailableError(AppError):
    status_code = 502


class ExpensePreviewTimeoutError(AppError):
    status_code = 504

    def __init__(
        self,
        message: str,
        *,
        metadata: ReceiptResponseMetadata | None = None,
        raw_response: str = "",
    ) -> None:
        self.metadata = metadata
        self.raw_response = raw_response
        super().__init__(message)


class ReceiptRecognitionError(Exception):
    """Контролируемый сбой с безопасным описанием и диагностикой ответа."""

    def __init__(
        self,
        code: ExpensePreviewJobError,
        reason: str,
        *,
        metadata: ReceiptResponseMetadata | None = None,
        validation: tuple[tuple[str, str], ...] = (),
        raw_response: str = "",
    ) -> None:
        self.code = code
        self.reason = reason
        self.metadata = metadata
        self.validation = validation
        self.raw_response = raw_response
        super().__init__(reason)

    @classmethod
    def from_validation(
        cls,
        exc: ValidationError,
        metadata: ReceiptResponseMetadata | None = None,
        raw_response: str = "",
    ) -> ReceiptRecognitionError:
        from core.entities import ExpensePreviewJobError

        validation = []
        for error in exc.errors(include_input=False, include_context=False, include_url=False):
            path = ""
            for segment in error["loc"]:
                if type(segment) is int:
                    path += f"[{segment}]"
                else:
                    safe = segment if segment in _VALIDATION_FIELDS else "?"
                    path += f".{safe}" if path else safe
            validation.append((path or "$", _VALIDATION_MESSAGES.get(error["type"], "Недопустимое значение")))
        return cls(
            ExpensePreviewJobError.INVALID_RESPONSE,
            "Ответ модели не прошёл проверку",
            metadata=metadata,
            validation=tuple(validation),
            raw_response=raw_response,
        )


class FiscalReceiptError(Exception):
    def __init__(self, code: ExpensePreviewJobError) -> None:
        self.code = code
        super().__init__(code.value)
