from collections.abc import Sequence
from uuid import UUID

from core.entities import StoredFile


class InMemoryFileRepository:
    def __init__(self, *, conflict_attempts: int = 0) -> None:
        self.items: dict[UUID, StoredFile] = {}
        self.conflict_attempts = conflict_attempts

    def seed(self, file: StoredFile) -> StoredFile:
        self.items[file.id] = file
        return file

    async def try_create(self, file: StoredFile) -> bool:
        if self.conflict_attempts > 0:
            self.conflict_attempts -= 1
            return False
        for existing in self.items.values():
            if existing.storage_key == file.storage_key:
                return False
            same_ws = file.workspace_id is not None and existing.workspace_id == file.workspace_id
            if same_ws and existing.stored_filename == file.stored_filename:
                return False
        self.items[file.id] = file
        return True

    async def list_stored_filenames(self, workspace_id: UUID, stem: str, extension: str) -> list[str]:
        base = f"{stem}{extension}"
        prefix = f"{stem}_"
        result: list[str] = []
        for item in self.items.values():
            if item.workspace_id != workspace_id:
                continue
            name = item.stored_filename
            if name == base or (name.startswith(prefix) and name.endswith(extension)):
                result.append(name)
        return result

    async def get_by_ids(self, workspace_id: UUID, file_ids: Sequence[UUID]) -> list[StoredFile]:
        wanted = set(file_ids)
        return [item for item in self.items.values() if item.workspace_id == workspace_id and item.id in wanted]
