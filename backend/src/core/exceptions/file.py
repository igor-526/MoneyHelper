from core.exceptions.base import AppError


class FileTooLargeError(AppError):
    status_code = 413


class StorageOperationError(AppError):
    status_code = 502


class StorageUnavailableError(AppError):
    status_code = 503
