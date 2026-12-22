from collections.abc import Sequence
from typing import Protocol


class UpsertRepositoryProtocol[T](Protocol):
    async def upsert_many(self, items: Sequence[T]) -> None: ...
