from collections.abc import Sequence
from uuid import UUID

from core.entities import Currency, ExpensePosition, Transaction, normalize_expense_position_unit
from core.exceptions import ClientError
from core.protocols.repositories import ExpensePositionRepositoryProtocol
from core.schemas.api import ExpensePositionCompatibleInput, ExpensePositionInput, ExpensePositionUpdate

from .money_validation_service import MoneyValidationService


class ExpensePositionService:
    def __init__(self, repository: ExpensePositionRepositoryProtocol) -> None:
        self._repository = repository

    async def with_positions(self, workspace_id: UUID, transactions: list[Transaction]) -> list[Transaction]:
        ids = [item.id for item in transactions]
        by_transaction = await self._repository.list_by_transaction_ids(workspace_id, ids)
        return [item.model_copy(update={"positions": by_transaction.get(item.id, ())}) for item in transactions]

    async def prepare(
        self,
        workspace_id: UUID,
        rows: Sequence[ExpensePositionInput | ExpensePositionCompatibleInput],
        currency: Currency,
        previous: Sequence[ExpensePosition] = (),
    ) -> tuple[ExpensePosition, ...]:
        positions = self._assemble(rows, currency, previous)
        await self._bind(workspace_id, positions)
        return positions

    def _assemble(
        self,
        rows: Sequence[ExpensePositionInput | ExpensePositionCompatibleInput],
        currency: Currency,
        previous: Sequence[ExpensePosition] = (),
    ) -> tuple[ExpensePosition, ...]:
        previous_by_id = {item.id: item for item in previous}
        positions = []
        for index, row in enumerate(rows, start=1):
            try:
                MoneyValidationService.validate_amount_precision(row.amount, currency)
            except ClientError as exc:
                raise ClientError(f"Позиция {index}. {exc.message}") from exc

            values = row.model_dump()
            position_id = values.pop("id", None)
            previous_position = previous_by_id.pop(position_id, None)
            if position_id is not None:
                if previous_position is None:
                    raise ClientError(f"Позиция {index}. Недопустимый идентификатор позиции расхода")
                values["id"] = position_id
            unit = normalize_expense_position_unit(row.unit)
            kept_unit = previous_position is not None and previous_position.unit == row.unit
            if row.unit is not None and unit is None and not kept_unit:
                raise ClientError(f"Позиция {index}. Выберите единицу измерения из каталога")
            values["unit"] = unit or row.unit
            positions.append(ExpensePosition(**values))
        return tuple(positions)

    async def replace(
        self, transaction: Transaction, previous: Sequence[ExpensePosition], positions: tuple[ExpensePosition, ...]
    ) -> Transaction:
        if previous or positions:
            product_ids = await self._bind(transaction.workspace_id, positions)
            await self._repository.replace(transaction.id, product_ids, previous, positions)
        return transaction.model_copy(update={"positions": positions})

    async def prepare_update(
        self, transaction: Transaction, rows: Sequence[ExpensePositionUpdate] | None, currency: Currency
    ) -> tuple[ExpensePosition, ...]:
        if rows is not None:
            return await self.prepare(transaction.workspace_id, rows, currency, transaction.positions)
        if transaction.positions and transaction.legs[0].currency_id != currency.id:
            raise ClientError("При смене валюты подтвердите суммы позиций или удалите их")
        await self._bind(transaction.workspace_id, transaction.positions)
        return transaction.positions

    async def _bind(self, workspace_id: UUID, positions: Sequence[ExpensePosition]) -> dict[str, UUID]:
        names = sorted({item.name for item in positions})
        if not names:
            return {}
        return await self._repository.resolve_product_ids(workspace_id, names)
