from typing import Protocol

from core.entities import ExpensePositionUnitEntry


class ExpensePositionUnitRepositoryProtocol(Protocol):
    async def list_units(self) -> list[ExpensePositionUnitEntry]: ...
