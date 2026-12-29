from core.protocols.repositories import ExpensePositionUnitRepositoryProtocol
from core.schemas.api import ExpensePositionUnitOut


class ExpensePositionUnitService:
    def __init__(self, repository: ExpensePositionUnitRepositoryProtocol) -> None:
        self._repository = repository

    async def list_units(self) -> list[ExpensePositionUnitOut]:
        return [
            ExpensePositionUnitOut(
                code=entry.code,
                label=entry.label,
                aliases=entry.aliases,
                base_code=entry.base_code,
                factor=format(entry.factor, "f"),
            )
            for entry in await self._repository.list_units()
        ]
