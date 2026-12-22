from enum import StrEnum


class ExpensePreviewJobStatus(StrEnum):
    """Статус задачи распознавания чека."""

    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class ExpensePreviewJobError(StrEnum):
    """Причина неуспешного завершения задачи распознавания чека."""

    TIMEOUT = "timeout"
    UNAVAILABLE = "unavailable"
    INTERRUPTED = "interrupted"
