from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from core.entities import Currency


class CurrencyByIdReaderProtocol(Protocol):
    async def get_by_id(self, currency_id: UUID) -> Currency | None: ...


class CurrencyExistenceCheckerProtocol(Protocol):
    async def missing_ids(self, currency_ids: Sequence[UUID]) -> set[UUID]:
        """Возвращает подмножество currency_ids, отсутствующее в справочнике. Пустое множество — все существуют."""
        ...


class CurrencyListReaderProtocol(Protocol):
    async def list(self, *, limit: int, offset: int) -> list[Currency]: ...

    async def count(self) -> int: ...
