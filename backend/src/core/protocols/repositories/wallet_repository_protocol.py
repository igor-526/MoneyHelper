from datetime import datetime
from typing import Protocol
from uuid import UUID

from core.entities import Wallet


class WalletCounterProtocol(Protocol):
    async def count(self, workspace_id: UUID) -> int: ...


class WalletCurrencyReaderProtocol(Protocol):
    async def get_currency_id_by_wallet(self, workspace_id: UUID) -> dict[UUID, UUID]: ...


class WalletUsageCheckerProtocol(Protocol):
    async def references_wallet(self, wallet_id: UUID) -> bool: ...


class WalletByIdReaderProtocol(Protocol):
    async def get_by_id(self, wallet_id: UUID, workspace_id: UUID, *, for_update: bool = False) -> Wallet | None: ...


class WalletRepositoryProtocol(WalletByIdReaderProtocol, WalletCounterProtocol, Protocol):
    async def add(self, wallet: Wallet) -> Wallet: ...

    async def list_available(self, workspace_id: UUID, *, limit: int, offset: int) -> list[Wallet]: ...

    async def count_available(self, workspace_id: UUID) -> int: ...

    async def list(self, workspace_id: UUID, *, limit: int, offset: int) -> list[Wallet]: ...

    async def get_for_attachment(
        self, wallet_id: UUID, workspace_id: UUID, *, for_update: bool = False
    ) -> Wallet | None: ...

    async def get_base_currency_id(self, wallet_id: UUID) -> UUID | None: ...

    async def attach(self, wallet_id: UUID, workspace_id: UUID, *, auto_topup_category_id: UUID | None) -> Wallet: ...

    async def has_auto_topup(self, wallet_id: UUID) -> bool: ...

    async def update(
        self, wallet_id: UUID, workspace_id: UUID, *, name: str, icon: str, currency_id: UUID, now: datetime
    ) -> Wallet | None: ...

    async def delete(self, wallet_id: UUID, workspace_id: UUID) -> bool: ...
