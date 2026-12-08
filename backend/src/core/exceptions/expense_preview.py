from core.exceptions.base import AppError


class ExpensePreviewTooLargeError(AppError):
    status_code = 413


class ExpensePreviewUnavailableError(AppError):
    status_code = 502


class ExpensePreviewTimeoutError(AppError):
    status_code = 504
