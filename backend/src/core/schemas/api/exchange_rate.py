from uuid import UUID

from pydantic import Field

from ..baseschema import BaseSchema, Money, Rate


class ExchangeCurrencyOut(BaseSchema):
    """Краткие сведения о валюте в сводке курсов."""

    id: UUID = Field(description="Идентификатор валюты")
    code: str = Field(description="Буквенный код валюты")


class ExchangeRateOut(BaseSchema):
    """Курс по последнему пополнению кошелька: пара сумм в валюте воркспейса и валюте кошелька."""

    workspace_amount: Money = Field(description="Сумма пополнения в валюте воркспейса, строка-десятичное")
    wallet_amount: Money = Field(description="Сумма пополнения в валюте кошелька, строка-десятичное")


class FixedExchangeRateOut(BaseSchema):
    """Последний фиксированный курс валюты кошелька к другой валюте."""

    target_currency: ExchangeCurrencyOut = Field(description="Целевая валюта курса")
    rate: Rate = Field(description="Единиц целевой валюты за единицу валюты кошелька, строка-десятичное")


class WalletExchangeRateOut(BaseSchema):
    """Курсы одного кошелька в валюте, отличной от валюты воркспейса."""

    id: UUID = Field(description="Идентификатор кошелька")
    name: str = Field(description="Название кошелька")
    rate: ExchangeRateOut | None = Field(description="Курс по последнему пополнению; null, если пополнений не было")
    fixed_rates: list[FixedExchangeRateOut] = Field(
        description="Последние фиксированные курсы к другим валютам, по коду валюты"
    )


class CurrencyExchangeRatesOut(BaseSchema):
    """Кошельки одной валюты с их курсами."""

    currency: ExchangeCurrencyOut = Field(description="Валюта кошельков")
    wallets: list[WalletExchangeRateOut] = Field(description="Кошельки в этой валюте, по названию")


class WorkspaceExchangeRatesOut(BaseSchema):
    """Сводка курсов валют кошельков воркспейса."""

    workspace_currency: ExchangeCurrencyOut = Field(description="Основная валюта воркспейса")
    currencies: list[CurrencyExchangeRatesOut] = Field(description="Валюты кошельков, по коду валюты")
