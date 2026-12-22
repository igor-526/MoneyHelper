from collections.abc import Sequence
from uuid import UUID

from core.entities import StoredFile

from .file_repository import InMemoryFileRepository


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
