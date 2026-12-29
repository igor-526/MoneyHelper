from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from core.entities import ExpensePreviewJobError

from .base import AppError


class ExpensePreviewTooLargeError(AppError):
    status_code = 413


class ExpensePreviewUnavailableError(AppError):
    status_code = 502


class ExpensePreviewTimeoutError(AppError):
    status_code = 504


class FiscalReceiptError(Exception):
    def __init__(self, code: ExpensePreviewJobError) -> None:
        self.code = code
        super().__init__(code.value)
