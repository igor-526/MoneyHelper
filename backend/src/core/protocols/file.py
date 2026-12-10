from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from core.entities.file import StoredFile


class ObjectStorage(Protocol):
    async def put_object(self, key: str, data: bytes, content_type: str) -> None: ...

    async def get_object(self, key: str) -> bytes: ...


class FileUrlBuilder(Protocol):
    def build_url(self, storage_key: str) -> str: ...


class FileWriter(Protocol):
    async def try_create(self, file: StoredFile) -> bool: ...


class FileNameReader(Protocol):
    async def list_stored_filenames(self, workspace_id: UUID, stem: str, extension: str) -> list[str]: ...


class FileLookup(Protocol):
    async def get_by_ids(self, workspace_id: UUID, file_ids: Sequence[UUID]) -> list[StoredFile]: ...


class TransactionFileWriter(Protocol):
    async def replace_for_transaction(self, transaction_id: UUID, file_ids: Sequence[UUID]) -> None: ...


class TransactionFileReader(Protocol):
    async def list_by_transaction_ids(self, transaction_ids: Sequence[UUID]) -> dict[UUID, list[StoredFile]]: ...


class TransactionFileRepository(TransactionFileReader, TransactionFileWriter, Protocol):
    pass
