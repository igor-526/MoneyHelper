from typing import Protocol
from uuid import UUID

from core.entities import Category, CategoryType
from core.exceptions import ClientError, NotFoundError
from core.protocols.expense_recognizer import RecognitionCategory
from core.protocols.repositories.currency_repository import CurrencyRepository
from core.protocols.repositories.wallet_repository import WalletRepository
from core.protocols.repositories.workspace_repository import WorkspaceRepository
from core.services.expense_preview import ExpensePreviewContext


class CategoryReader(Protocol):
    async def list(
        self, workspace_id: UUID, *, type: CategoryType | None, limit: int, offset: int
    ) -> list[Category]: ...


def _category_path(category: Category, by_id: dict[UUID, Category]) -> str:
    parts = [category.name]
    seen = {category.id}
    while category.parent_id in by_id and category.parent_id not in seen:
        category = by_id[category.parent_id]
        seen.add(category.id)
        parts.append(category.name)
    return " / ".join(reversed(parts))


class ExpensePreviewContextReader:
    def __init__(
        self,
        workspaces: WorkspaceRepository,
        wallets: WalletRepository,
        categories: CategoryReader,
        currencies: CurrencyRepository,
    ) -> None:
        self._workspaces = workspaces
        self._wallets = wallets
        self._categories = categories
        self._currencies = currencies

    async def read(
        self, workspace_id: UUID, user_id: UUID, wallet_id: UUID, category_ids: list[UUID]
    ) -> ExpensePreviewContext:
        workspace = await self._workspaces.get_by_id(workspace_id, user_id)
        if workspace is None:
            raise NotFoundError("Воркспейс не найден")
        wallet = await self._wallets.get_by_id(wallet_id, workspace_id)
        if wallet is None:
            raise NotFoundError("Кошелёк не найден")
        currency = await self._currencies.get_by_id(wallet.currency_id)
        if currency is None:
            raise NotFoundError("Валюта кошелька не найдена")
        topup_currency = (
            await self._currencies.get_by_id(workspace.currency_id)
            if wallet.auto_topup_category_id is not None and workspace.currency_id != wallet.currency_id
            else None
        )

        categories: dict[UUID, Category] = {}
        offset = 0
        while page := await self._categories.list(workspace_id, type=None, limit=100, offset=offset):
            categories.update((category.id, category) for category in page)
            offset += len(page)
        if any(category_id not in categories for category_id in category_ids):
            raise NotFoundError("Категория не найдена")
        if any(categories[category_id].type is not CategoryType.EXPENSE for category_id in category_ids):
            raise ClientError("Допустимы только категории расходов")
        selected = dict.fromkeys(category_ids) if category_ids else categories
        allowed = tuple(
            RecognitionCategory(category_id, _category_path(categories[category_id], categories))
            for category_id in selected
            if categories[category_id].type is CategoryType.EXPENSE
        )
        if not allowed:
            raise ClientError("Добавьте хотя бы одну категорию расходов")
        return ExpensePreviewContext(currency, topup_currency, allowed, wallet.auto_topup_category_id)
