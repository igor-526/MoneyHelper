from datetime import date as CalendarDate
from datetime import datetime
from decimal import Decimal
from fractions import Fraction
from uuid import UUID

from pydantic import ConfigDict, Field

from ..baseschema import BaseSchema


class ExchangeCurrency(BaseSchema):
    """Валюта в расчётах курсов."""

    model_config = ConfigDict(frozen=True)

    id: UUID = Field(description="Идентификатор валюты")
    code: str = Field(description="Код валюты")


class ExchangeRate(BaseSchema):
    """Курс по последнему пополнению: пара сумм в валютах воркспейса и кошелька."""

    model_config = ConfigDict(frozen=True)

    workspace_amount: Decimal = Field(description="Сумма пополнения в валюте воркспейса")
    wallet_amount: Decimal = Field(description="Сумма пополнения в валюте кошелька")


class FixedExchangeRate(BaseSchema):
    """Фиксированный курс кошелька к целевой валюте."""

    model_config = ConfigDict(frozen=True)

    target_currency: ExchangeCurrency = Field(description="Целевая валюта")
    rate: Decimal = Field(description="Значение фиксированного курса")


class WalletExchangeRate(BaseSchema):
    """Курсы одного кошелька: по пополнениям и фиксированные."""

    model_config = ConfigDict(frozen=True)

    id: UUID = Field(description="Идентификатор кошелька")
    name: str = Field(description="Название кошелька")
    rate: ExchangeRate | None = Field(description="Курс по последнему пополнению, если оно есть")
    fixed_rates: list[FixedExchangeRate] = Field(default_factory=list, description="Фиксированные курсы")


class CurrencyExchangeRates(BaseSchema):
    """Курсы кошельков в одной валюте."""

    model_config = ConfigDict(frozen=True)

    currency: ExchangeCurrency = Field(description="Валюта кошельков")
    wallets: list[WalletExchangeRate] = Field(description="Курсы кошельков в этой валюте")


class WorkspaceExchangeRates(BaseSchema):
    """Курсы валют кошельков воркспейса к его основной валюте."""

    model_config = ConfigDict(frozen=True)

    workspace_currency: ExchangeCurrency = Field(description="Основная валюта воркспейса")
    currencies: list[CurrencyExchangeRates] = Field(description="Курсы, сгруппированные по валютам")


class WalletExchangeSource(BaseSchema):
    """Кошелёк как источник курса вместе с его валютой."""

    model_config = ConfigDict(frozen=True)

    currency: ExchangeCurrency = Field(description="Валюта кошелька")
    wallet: WalletExchangeRate = Field(description="Курсы кошелька")


class WorkspaceExchangeSources(BaseSchema):
    """Источники курсов воркспейса в плоском виде."""

    model_config = ConfigDict(frozen=True)

    workspace_currency: ExchangeCurrency = Field(description="Основная валюта воркспейса")
    sources: list[WalletExchangeSource] = Field(description="Кошельки-источники курсов")


class TopupHistoryBaseline(BaseSchema):
    """Валюты воркспейса и кошельков для отбора пополнений в историю курсов."""

    model_config = ConfigDict(frozen=True)

    workspace_currency_id: UUID = Field(description="Идентификатор основной валюты воркспейса")
    wallet_currencies: dict[UUID, UUID] = Field(
        description="Соответствие идентификатора кошелька идентификатору его валюты"
    )


class ExchangeRatePoint(BaseSchema):
    """Точка истории курса за календарный день."""

    model_config = ConfigDict(frozen=True)

    date: CalendarDate = Field(description="Календарный день")
    rate: Decimal = Field(description="Курс на этот день")


class ExchangeRateHistory(BaseSchema):
    """История курса одной валюты к другой по дням."""

    model_config = ConfigDict(frozen=True)

    base_currency_id: UUID = Field(description="Идентификатор базовой валюты")
    quote_currency_id: UUID = Field(description="Идентификатор котируемой валюты")
    points: tuple[ExchangeRatePoint, ...] = Field(description="Дневные точки курса по всем кошелькам")
    wallet_points: dict[UUID, tuple[ExchangeRatePoint, ...]] = Field(
        description="Точки курса по идентификатору кошелька"
    )


class TopupRateObservation(BaseSchema):
    """Курс, наблюдаемый по одному пополнению."""

    model_config = ConfigDict(frozen=True)

    id: UUID = Field(description="Идентификатор пополнения")
    wallet_id: UUID = Field(description="Идентификатор кошелька")
    occurred_at: datetime = Field(description="Момент пополнения")
    rate: Fraction = Field(description="Точный курс пополнения в виде дроби")


class WalletRate(BaseSchema):
    """Средний курс валюты кошелька к валюте воркспейса."""

    model_config = ConfigDict(frozen=True)

    workspace_currency_id: UUID = Field(description="Идентификатор валюты воркспейса")
    wallet_currency_id: UUID = Field(description="Идентификатор валюты кошелька")
    rate: Decimal | None = Field(description="Средний курс, если по кошельку есть данные")
