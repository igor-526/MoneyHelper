from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from core.entities import StoredFile


class FileWriterProtocol(Protocol):
    async def try_create(self, file: StoredFile) -> bool: ...


class FileNameReaderProtocol(Protocol):
    async def list_stored_filenames(self, workspace_id: UUID, stem: str, extension: str) -> list[str]: ...


class FileLookupProtocol(Protocol):
    async def get_by_ids(self, workspace_id: UUID, file_ids: Sequence[UUID]) -> list[StoredFile]: ...
