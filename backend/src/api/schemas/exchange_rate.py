from uuid import UUID

from core.schemas.base import Schema
from core.schemas.money import Money
from core.schemas.rate import Rate


class ExchangeCurrencyOut(Schema):
    id: UUID
    code: str


class ExchangeRateOut(Schema):
    workspace_amount: Money
    wallet_amount: Money


class FixedExchangeRateOut(Schema):
    target_currency: ExchangeCurrencyOut
    rate: Rate


class WalletExchangeRateOut(Schema):
    id: UUID
    name: str
    rate: ExchangeRateOut | None
    fixed_rates: list[FixedExchangeRateOut]


class CurrencyExchangeRatesOut(Schema):
    currency: ExchangeCurrencyOut
    wallets: list[WalletExchangeRateOut]


class WorkspaceExchangeRatesOut(Schema):
    workspace_currency: ExchangeCurrencyOut
    currencies: list[CurrencyExchangeRatesOut]
