from collections.abc import Sequence
from urllib.parse import quote
from uuid import UUID

from core.entities.file import StoredFile
from core.exceptions import StorageOperationError


class InMemoryObjectStorage:
    def __init__(self, *, fail_put: bool = False, fail_get: bool = False) -> None:
        self.objects: dict[str, tuple[bytes, str]] = {}
        self.put_calls: list[tuple[str, bytes, str]] = []
        self.get_calls: list[str] = []
        self.fail_put = fail_put
        self.fail_get = fail_get

    async def put_object(self, key: str, data: bytes, content_type: str) -> None:
        if self.fail_put:
            raise StorageOperationError("Не удалось обратиться к файловому хранилищу")
        self.put_calls.append((key, data, content_type))
        self.objects[key] = (data, content_type)

    async def get_object(self, key: str) -> bytes:
        if self.fail_get or key not in self.objects:
            raise StorageOperationError("Не удалось обратиться к файловому хранилищу")
        self.get_calls.append(key)
        return self.objects[key][0]


class FakeFileUrlBuilder:
    def __init__(self, base_url: str = "http://localhost:9000/moneyhelper") -> None:
        self._base_url = base_url.rstrip("/")

    def build_url(self, storage_key: str) -> str:
        encoded = quote(storage_key.lstrip("/"), safe="/")
        if not self._base_url:
            return f"/{encoded}"
        return f"{self._base_url}/{encoded}"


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


class InMemoryTransactionFileRepository:
    def __init__(self, files: InMemoryFileRepository) -> None:
        self._files = files
        self.links: dict[UUID, list[UUID]] = {}

    async def replace_for_transaction(self, transaction_id: UUID, file_ids: Sequence[UUID]) -> None:
        if not file_ids:
            self.links.pop(transaction_id, None)
            return
        self.links[transaction_id] = list(file_ids)

    async def attach_to_transactions(self, transaction_ids: Sequence[UUID], file_ids: Sequence[UUID]) -> None:
        if not transaction_ids or not file_ids:
            return
        for transaction_id in transaction_ids:
            existing = self.links.setdefault(transaction_id, [])
            for file_id in file_ids:
                if file_id not in existing:
                    existing.append(file_id)

    async def list_by_transaction_ids(self, transaction_ids: Sequence[UUID]) -> dict[UUID, list[StoredFile]]:
        result: dict[UUID, list[StoredFile]] = {}
        for transaction_id in transaction_ids:
            file_ids = self.links.get(transaction_id, [])
            attached = [self._files.items[fid] for fid in file_ids if fid in self._files.items]
            if attached:
                result[transaction_id] = attached
        return result
