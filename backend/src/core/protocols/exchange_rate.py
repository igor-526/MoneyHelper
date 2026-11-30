from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from core.entities.exchange_rate import ExchangeCurrency, WalletExchangeRate


@dataclass(frozen=True)
class WalletExchangeSource:
    currency: ExchangeCurrency
    wallet: WalletExchangeRate


@dataclass(frozen=True)
class WorkspaceExchangeSources:
    workspace_currency: ExchangeCurrency
    sources: list[WalletExchangeSource]


class ExchangeRateReader(Protocol):
    async def read_sources(self, workspace_id: UUID, user_id: UUID) -> WorkspaceExchangeSources | None: ...
