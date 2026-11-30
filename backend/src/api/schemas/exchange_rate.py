from uuid import UUID

from core.schemas.base import Schema
from core.schemas.money import Money


class ExchangeCurrencyOut(Schema):
    id: UUID
    code: str


class ExchangeRateOut(Schema):
    workspace_amount: Money
    wallet_amount: Money


class WalletExchangeRateOut(Schema):
    id: UUID
    name: str
    rate: ExchangeRateOut | None


class CurrencyExchangeRatesOut(Schema):
    currency: ExchangeCurrencyOut
    wallets: list[WalletExchangeRateOut]


class WorkspaceExchangeRatesOut(Schema):
    workspace_currency: ExchangeCurrencyOut
    currencies: list[CurrencyExchangeRatesOut]
