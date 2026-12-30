from enum import StrEnum


class ExpensePreviewJobStatus(StrEnum):
    """Статус задачи распознавания чека."""

    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class ExpensePreviewJobError(StrEnum):
    """Причина неуспешного завершения задачи распознавания чека."""

    NO_PRICES = "no_prices"
    NO_RECEIPT = "no_receipt"
    INVALID_RESPONSE = "invalid_response"
    PROVIDER_ERROR = "provider_error"
    TIMEOUT = "timeout"
    UNAVAILABLE = "unavailable"
    INTERRUPTED = "interrupted"
    QR_PENDING = "qr_pending"
    QR_RATE_LIMIT = "qr_rate_limit"
    QR_REJECTED = "qr_rejected"
    QR_INVALID = "qr_invalid"
