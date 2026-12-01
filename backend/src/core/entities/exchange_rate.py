from dataclasses import dataclass, field
from decimal import Decimal
from uuid import UUID


@dataclass(frozen=True)
class ExchangeCurrency:
    id: UUID
    code: str


@dataclass(frozen=True)
class ExchangeRate:
    workspace_amount: Decimal
    wallet_amount: Decimal


@dataclass(frozen=True)
class FixedExchangeRate:
    target_currency: ExchangeCurrency
    rate: Decimal


@dataclass(frozen=True)
class WalletExchangeRate:
    id: UUID
    name: str
    rate: ExchangeRate | None
    fixed_rates: list[FixedExchangeRate] = field(default_factory=list)


@dataclass(frozen=True)
class CurrencyExchangeRates:
    currency: ExchangeCurrency
    wallets: list[WalletExchangeRate]


@dataclass(frozen=True)
class WorkspaceExchangeRates:
    workspace_currency: ExchangeCurrency
    currencies: list[CurrencyExchangeRates]
