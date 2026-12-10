from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID

from core.entities import Wallet
from core.exceptions import ConflictError

if TYPE_CHECKING:
    from tests.fakes.fixed_rate_repository import InMemoryFixedRateRepository
    from tests.fakes.transaction_repository import InMemoryTransactionRepository
    from tests.fakes.workspace_repository import InMemoryWorkspaceRepository


class InMemoryWalletRepository:
    def __init__(
        self,
        workspaces: InMemoryWorkspaceRepository | None = None,
        transactions: InMemoryTransactionRepository | None = None,
        fixed_rates: InMemoryFixedRateRepository | None = None,
    ) -> None:
        self._workspaces = workspaces
        self._transactions = transactions
        self._fixed_rates = fixed_rates
        self._wallets: dict[UUID, Wallet] = {}
        self._links: dict[tuple[UUID, UUID], UUID | None] = {}
        self._owners: dict[UUID, UUID] = {}
        self._base_currencies: dict[UUID, UUID] = {}

    def bind(
        self,
        *,
        workspaces: InMemoryWorkspaceRepository | None = None,
        transactions: InMemoryTransactionRepository | None = None,
        fixed_rates: InMemoryFixedRateRepository | None = None,
    ) -> None:
        if workspaces is not None:
            self._workspaces = workspaces
        if transactions is not None:
            self._transactions = transactions
        if fixed_rates is not None:
            self._fixed_rates = fixed_rates

    def linked_wallet_ids(self, workspace_id: UUID) -> set[UUID]:
        return {wallet_id for ws_id, wallet_id in self._links if ws_id == workspace_id}

    def _workspace_count(self, wallet_id: UUID) -> int:
        return sum(1 for _, wid in self._links if wid == wallet_id)

    def _materialize(self, wallet: Wallet, workspace_id: UUID, auto_topup_category_id: UUID | None) -> Wallet:
        return wallet.model_copy(
            update={
                "workspace_id": workspace_id,
                "auto_topup_category_id": auto_topup_category_id,
                "workspace_count": self._workspace_count(wallet.id),
            }
        )

    async def add(self, wallet: Wallet) -> Wallet:
        self._wallets[wallet.id] = wallet.model_copy(update={"auto_topup_category_id": None})
        self._links[(wallet.workspace_id, wallet.id)] = wallet.auto_topup_category_id
        if self._workspaces is not None:
            ws = self._workspaces.raw(wallet.workspace_id)
            if ws is not None:
                self._owners[wallet.id] = ws.user_id
                self._base_currencies[wallet.id] = ws.currency_id
        return self._materialize(self._wallets[wallet.id], wallet.workspace_id, wallet.auto_topup_category_id)

    async def get_by_id(self, wallet_id: UUID, workspace_id: UUID, *, for_update: bool = False) -> Wallet | None:
        wallet = self._wallets.get(wallet_id)
        if wallet is None or (workspace_id, wallet_id) not in self._links:
            return None
        return self._materialize(wallet, workspace_id, self._links[(workspace_id, wallet_id)])

    def _is_available(self, wallet_id: UUID, workspace_id: UUID, user_id: UUID, currency_id: UUID) -> bool:
        if self._owners.get(wallet_id) != user_id or self._base_currencies.get(wallet_id) != currency_id:
            return False
        return (workspace_id, wallet_id) not in self._links and self._workspace_count(wallet_id) > 0

    async def list_available(self, workspace_id: UUID, *, limit: int, offset: int) -> list[Wallet]:
        if self._workspaces is None:
            return []
        ws = self._workspaces.raw(workspace_id)
        if ws is None:
            return []
        items = sorted(
            (
                self._materialize(wallet, workspace_id, None)
                for wallet in self._wallets.values()
                if self._is_available(wallet.id, workspace_id, ws.user_id, ws.currency_id)
            ),
            key=lambda wallet: (wallet.created_at, wallet.id),
        )
        return items[offset : offset + limit]

    async def count_available(self, workspace_id: UUID) -> int:
        if self._workspaces is None:
            return 0
        ws = self._workspaces.raw(workspace_id)
        if ws is None:
            return 0
        return sum(
            1
            for wallet in self._wallets.values()
            if self._is_available(wallet.id, workspace_id, ws.user_id, ws.currency_id)
        )

    async def list(self, workspace_id: UUID, *, limit: int, offset: int) -> list[Wallet]:
        items = sorted(
            (
                self._materialize(self._wallets[wallet_id], workspace_id, auto_cat)
                for (ws_id, wallet_id), auto_cat in self._links.items()
                if ws_id == workspace_id and wallet_id in self._wallets
            ),
            key=lambda wallet: (wallet.created_at, wallet.id),
        )
        return items[offset : offset + limit]

    async def count(self, workspace_id: UUID) -> int:
        return sum(1 for ws_id, wallet_id in self._links if ws_id == workspace_id and wallet_id in self._wallets)

    async def get_for_attachment(
        self, wallet_id: UUID, workspace_id: UUID, *, for_update: bool = False
    ) -> Wallet | None:
        wallet = self._wallets.get(wallet_id)
        if wallet is None or self._workspace_count(wallet_id) == 0:
            return None
        if self._workspaces is not None:
            ws = self._workspaces.raw(workspace_id)
            if ws is None or self._owners.get(wallet_id) != ws.user_id:
                return None
        return self._materialize(wallet, workspace_id, None)

    async def get_base_currency_id(self, wallet_id: UUID) -> UUID | None:
        return self._base_currencies.get(wallet_id)

    async def attach(self, wallet_id: UUID, workspace_id: UUID, *, auto_topup_category_id: UUID | None) -> Wallet:
        if (workspace_id, wallet_id) in self._links:
            raise ConflictError("Кошелёк уже подключён к воркспейсу")
        self._links[(workspace_id, wallet_id)] = auto_topup_category_id
        return self._materialize(self._wallets[wallet_id], workspace_id, auto_topup_category_id)

    async def has_auto_topup(self, wallet_id: UUID) -> bool:
        return any(auto_cat is not None for (_, wid), auto_cat in self._links.items() if wid == wallet_id)

    async def get_currency_id_by_wallet(self, workspace_id: UUID) -> dict[UUID, UUID]:
        return {
            wallet_id: self._wallets[wallet_id].currency_id
            for ws_id, wallet_id in self._links
            if ws_id == workspace_id and wallet_id in self._wallets
        }

    async def update(
        self, wallet_id: UUID, workspace_id: UUID, *, name: str, icon: str, currency_id: UUID, now: datetime
    ) -> Wallet | None:
        wallet = self._wallets.get(wallet_id)
        if wallet is None or (workspace_id, wallet_id) not in self._links:
            return None
        updated = wallet.model_copy(update={"name": name, "icon": icon, "currency_id": currency_id, "updated_at": now})
        self._wallets[wallet_id] = updated
        return self._materialize(updated, workspace_id, self._links[(workspace_id, wallet_id)])

    async def delete(self, wallet_id: UUID, workspace_id: UUID) -> bool:
        wallet = self._wallets.get(wallet_id)
        if wallet is None or (workspace_id, wallet_id) not in self._links:
            return False
        if self._workspace_count(wallet_id) <= 1:
            del self._links[(workspace_id, wallet_id)]
            del self._wallets[wallet_id]
            self._owners.pop(wallet_id, None)
            self._base_currencies.pop(wallet_id, None)
            if self._transactions is not None:
                self._transactions.delete_for_wallets({wallet_id})
            if self._fixed_rates is not None:
                self._fixed_rates.delete_for_wallets({wallet_id})
            return True

        if self._transactions is not None:
            await self._transactions.retain_topups_as_rate_only(workspace_id, {wallet_id})
            self._transactions.delete_workspace_transactions(workspace_id, {wallet_id})
        del self._links[(workspace_id, wallet_id)]
        return True

    async def cleanup_for_deleted_workspace(self, workspace_id: UUID) -> None:
        wallet_ids = self.linked_wallet_ids(workspace_id)
        shared_ids = {wid for wid in wallet_ids if self._workspace_count(wid) > 1}
        solo_ids = wallet_ids - shared_ids
        if self._transactions is not None:
            if shared_ids:
                await self._transactions.retain_topups_as_rate_only(workspace_id, shared_ids)
            self._transactions.delete_workspace_transactions(workspace_id)
            if solo_ids:
                self._transactions.delete_for_wallets(solo_ids)
        if self._fixed_rates is not None and solo_ids:
            self._fixed_rates.delete_for_wallets(solo_ids)
        for wallet_id in wallet_ids:
            self._links.pop((workspace_id, wallet_id), None)
        for wallet_id in solo_ids:
            self._wallets.pop(wallet_id, None)
            self._owners.pop(wallet_id, None)
            self._base_currencies.pop(wallet_id, None)
