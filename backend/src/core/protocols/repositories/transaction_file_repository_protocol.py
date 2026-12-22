from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from core.entities import StoredFile


class TransactionFileWriterProtocol(Protocol):
    async def replace_for_transaction(self, transaction_id: UUID, file_ids: Sequence[UUID]) -> None: ...


class TransactionFileReaderProtocol(Protocol):
    async def list_by_transaction_ids(self, transaction_ids: Sequence[UUID]) -> dict[UUID, list[StoredFile]]: ...


class TransactionFileRepositoryProtocol(TransactionFileReaderProtocol, TransactionFileWriterProtocol, Protocol):
    pass
