from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from core.entities import CategoryType, Wallet
from core.exceptions import ClientError, ConflictError, NotFoundError
from core.protocols.repositories import (
    CategoryTreeLockerProtocol,
    CurrencyExistenceCheckerProtocol,
    IconLookupProtocol,
    WalletRepositoryProtocol,
    WalletUsageCheckerProtocol,
    WorkspaceCurrencyReaderProtocol,
)

from .icon_service import UNKNOWN_ICON_MESSAGE

NOT_FOUND_MESSAGE = "Кошелёк не найден"
CURRENCY_CHANGE_CONFLICT_MESSAGE = "Валюту кошелька нельзя изменить: есть операции или ручные курсы"
DELETE_CONFLICT_MESSAGE = "Последнее подключение: подтвердите удаление кошелька и всех его данных"


class WalletService:
    def __init__(
        self,
        wallets: WalletRepositoryProtocol,
        currencies: CurrencyExistenceCheckerProtocol,
        usage_checkers: Sequence[WalletUsageCheckerProtocol],
        categories: CategoryTreeLockerProtocol,
        workspaces: WorkspaceCurrencyReaderProtocol,
        icons: IconLookupProtocol,
    ) -> None:
        self._wallets = wallets
        self._currencies = currencies
        self._usage_checkers = usage_checkers
        self._categories = categories
        self._workspaces = workspaces
        self._icons = icons

    async def create_wallet(
        self,
        workspace_id: UUID,
        *,
        name: str,
        icon: str,
        currency_id: UUID,
        auto_topup_category_id: UUID | None = None,
    ) -> Wallet:
        await self._ensure_icon_exists(icon)
        await self._ensure_currency_exists(currency_id)
        if auto_topup_category_id is not None:
            await self._validate_auto_topup(workspace_id, currency_id, auto_topup_category_id)
        wallet = Wallet(
            workspace_id=workspace_id,
            name=name,
            icon=icon,
            currency_id=currency_id,
            auto_topup_category_id=auto_topup_category_id,
        )
        return await self._wallets.add(wallet)

    async def get_wallet(self, wallet_id: UUID, workspace_id: UUID) -> Wallet:
        return await self._get_wallet(wallet_id, workspace_id)

    async def list_wallets(self, workspace_id: UUID, *, limit: int, offset: int) -> tuple[list[Wallet], int]:
        items = await self._wallets.list(workspace_id, limit=limit, offset=offset)
        total = await self._wallets.count(workspace_id)
        return items, total

    async def list_available_wallets(self, workspace_id: UUID, *, limit: int, offset: int) -> tuple[list[Wallet], int]:
        items = await self._wallets.list_available(workspace_id, limit=limit, offset=offset)
        total = await self._wallets.count_available(workspace_id)
        return items, total

    async def attach_wallet(
        self, wallet_id: UUID, workspace_id: UUID, *, auto_topup_category_id: UUID | None = None
    ) -> Wallet:
        workspace_currency_id = await self._workspaces.get_currency_id(workspace_id, for_share=True)
        if workspace_currency_id is None:
            raise NotFoundError("Воркспейс не найден")
        wallet = await self._wallets.get_for_attachment(wallet_id, workspace_id, for_update=True)
        if wallet is None:
            raise NotFoundError(NOT_FOUND_MESSAGE)
        if await self._wallets.get_by_id(wallet_id, workspace_id) is not None:
            raise ConflictError("Кошелёк уже подключён к воркспейсу")
        if await self._wallets.get_base_currency_id(wallet_id) != workspace_currency_id:
            raise ConflictError("Основные валюты воркспейсов должны совпадать")
        if auto_topup_category_id is not None:
            await self._validate_auto_topup(workspace_id, wallet.currency_id, auto_topup_category_id)
        return await self._wallets.attach(wallet_id, workspace_id, auto_topup_category_id=auto_topup_category_id)

    async def update_wallet(
        self, wallet_id: UUID, workspace_id: UUID, *, name: str, icon: str, currency_id: UUID
    ) -> Wallet:
        await self._ensure_icon_exists(icon)
        current = await self._get_wallet(wallet_id, workspace_id, for_update=True)
        if currency_id != current.currency_id:
            if await self._wallets.has_auto_topup(wallet_id):
                raise ConflictError("Валюту кошелька с автопополнением нельзя изменить")
            await self._ensure_currency_exists(currency_id)
            await self._ensure_wallet_unused(wallet_id, CURRENCY_CHANGE_CONFLICT_MESSAGE)
        wallet = await self._wallets.update(
            wallet_id, workspace_id, name=name, icon=icon, currency_id=currency_id, now=datetime.now(UTC)
        )
        if wallet is None:
            raise NotFoundError(NOT_FOUND_MESSAGE)
        return wallet

    async def delete_wallet(self, wallet_id: UUID, workspace_id: UUID, *, confirm_delete: bool = False) -> None:
        wallet = await self._get_wallet(wallet_id, workspace_id, for_update=True)
        if wallet.workspace_count == 1 and not confirm_delete:
            raise ConflictError(DELETE_CONFLICT_MESSAGE)
        deleted = await self._wallets.delete(wallet_id, workspace_id)
        if not deleted:
            raise NotFoundError(NOT_FOUND_MESSAGE)

    async def _ensure_icon_exists(self, icon: str) -> None:
        if not await self._icons.exists(icon):
            raise ClientError(UNKNOWN_ICON_MESSAGE)

    async def _get_wallet(self, wallet_id: UUID, workspace_id: UUID, *, for_update: bool = False) -> Wallet:
        wallet = await self._wallets.get_by_id(wallet_id, workspace_id, for_update=for_update)
        if wallet is None:
            raise NotFoundError(NOT_FOUND_MESSAGE)
        return wallet

    async def _validate_auto_topup(self, workspace_id: UUID, currency_id: UUID, category_id: UUID) -> None:
        await self._categories.lock_tree(workspace_id)
        category = await self._categories.get_by_id(category_id, workspace_id)
        if category is None:
            raise NotFoundError("Категория не найдена")
        if category.type is not CategoryType.INCOME:
            raise ClientError("Для автопополнения нужна категория дохода")
        workspace_currency_id = await self._workspaces.get_currency_id(workspace_id)
        if workspace_currency_id is None:
            raise NotFoundError("Воркспейс не найден")
        if currency_id == workspace_currency_id:
            raise ClientError("Валюты кошелька и автопополнения должны отличаться")

    async def _ensure_currency_exists(self, currency_id: UUID) -> None:
        if await self._currencies.missing_ids([currency_id]):
            raise ClientError(f"Неизвестный currency_id: {currency_id}")

    async def _ensure_wallet_unused(self, wallet_id: UUID, message: str) -> None:
        for checker in self._usage_checkers:
            if await checker.references_wallet(wallet_id):
                raise ConflictError(message)
