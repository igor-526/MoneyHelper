from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, localcontext
from fractions import Fraction
from uuid import UUID

from core.entities import DatedTopupLegRecord
from core.entities.fixed_rate import FixedRateObservation
from core.exceptions import ClientError, NotFoundError
from core.protocols import ExchangeRateHistoryReader, WalletCurrencyReader, WorkspaceCurrencyReader
from core.protocols.exchange_rate_history_reader import FixedRateHistoryReader, TopupHistoryBaseline
from core.schemas.rate import RATE_DECIMAL_PLACES, RATE_MAX_DIGITS
from core.schemas.tags import TagFilter

INVALID_BASE_CURRENCY_MESSAGE = "Недопустимая валюта курса"
INVALID_DATE_RANGE_MESSAGE = "date_from не может быть позже date_to"
WORKSPACE_NOT_FOUND_MESSAGE = "Воркспейс не найден"
RATE_SCALE = 10**RATE_DECIMAL_PLACES


@dataclass(frozen=True)
class ExchangeRatePoint:
    date: date
    rate: Decimal


@dataclass(frozen=True)
class ExchangeRateHistory:
    base_currency_id: UUID
    quote_currency_id: UUID
    points: tuple[ExchangeRatePoint, ...]
    wallet_points: dict[UUID, tuple[ExchangeRatePoint, ...]]


@dataclass(frozen=True)
class TopupRateObservation:
    id: UUID
    wallet_id: UUID
    occurred_at: datetime
    rate: Fraction


class ExchangeRateHistoryService:
    def __init__(
        self,
        history: ExchangeRateHistoryReader,
        fixed_rates: FixedRateHistoryReader,
        wallets: WalletCurrencyReader,
        workspaces: WorkspaceCurrencyReader,
    ) -> None:
        self._history = history
        self._fixed_rates = fixed_rates
        self._wallets = wallets
        self._workspaces = workspaces

    async def get_history(
        self,
        workspace_id: UUID,
        *,
        base_currency_id: UUID,
        date_from: datetime | None,
        date_to: datetime | None,
        include_excluded: bool = False,
        quote_currency_id: UUID | None = None,
        wallet_id: UUID | None = None,
        tag_filter: TagFilter | None = None,
    ) -> ExchangeRateHistory:
        if date_from is not None and date_to is not None and date_from > date_to:
            raise ClientError(INVALID_DATE_RANGE_MESSAGE)
        workspace_currency_id = await self._workspaces.get_currency_id(workspace_id)
        if workspace_currency_id is None:
            raise NotFoundError(WORKSPACE_NOT_FOUND_MESSAGE)
        if quote_currency_id is not None and quote_currency_id != workspace_currency_id:
            raise ClientError("Недопустимая валюта котировки")
        if base_currency_id == workspace_currency_id:
            raise ClientError(INVALID_BASE_CURRENCY_MESSAGE)

        wallet_currencies = await self._wallets.get_currency_id_by_wallet(workspace_id)
        if wallet_id is not None and wallet_id not in wallet_currencies:
            raise NotFoundError("Кошелёк не найден")
        fixed = await self._fixed_rates.read_target(
            workspace_id, base_currency_id, wallet_id=wallet_id, date_from=date_from, date_to=date_to
        )
        if base_currency_id not in wallet_currencies.values() and fixed is None:
            raise ClientError(INVALID_BASE_CURRENCY_MESSAGE)

        direct_wallets = {
            source_id
            for source_id, currency_id in wallet_currencies.items()
            if currency_id == base_currency_id and (wallet_id is None or source_id == wallet_id)
        }
        fixed_by_wallet: dict[UUID, list[FixedRateObservation]] = defaultdict(list)
        for observation in fixed or ():
            if observation.wallet_id in wallet_currencies:
                fixed_by_wallet[observation.wallet_id].append(observation)
        wallet_ids = direct_wallets | fixed_by_wallet.keys()
        if not wallet_ids:
            return ExchangeRateHistory(base_currency_id, workspace_currency_id, (), {})

        legs = await self._history.list_dated_topup_legs(
            workspace_id,
            date_from=date_from,
            date_to=date_to,
            include_excluded=include_excluded,
            wallet_ids=list(wallet_ids),
            baseline=TopupHistoryBaseline(
                workspace_currency_id, {source_id: wallet_currencies[source_id] for source_id in fixed_by_wallet}
            )
            if fixed_by_wallet and date_from is not None
            else None,
            tag_filter=tag_filter,
        )
        topups_by_wallet: dict[UUID, list[TopupRateObservation]] = defaultdict(list)
        for topup in _topup_observations(legs, wallet_currencies, workspace_currency_id):
            topups_by_wallet[topup.wallet_id].append(topup)

        samples_by_date: dict[date, list[Fraction]] = defaultdict(list)
        wallet_points: dict[UUID, tuple[ExchangeRatePoint, ...]] = {}

        for source_id, topups in topups_by_wallet.items():
            samples = (
                _direct_samples(topups, date_from)
                if source_id in direct_wallets
                else _cross_samples(topups, fixed_by_wallet[source_id], date_from)
            )
            samples_by_wallet: dict[date, list[Fraction]] = defaultdict(list)
            for point_date, rate in samples:
                samples_by_date[point_date].append(rate)
                samples_by_wallet[point_date].append(rate)
            if samples_by_wallet:
                wallet_points[source_id] = _daily_points(samples_by_wallet)

        return ExchangeRateHistory(
            base_currency_id, workspace_currency_id, _daily_points(samples_by_date), wallet_points
        )


def _topup_observations(
    legs: Sequence[DatedTopupLegRecord], wallet_currencies: dict[UUID, UUID], workspace_currency_id: UUID
) -> Iterable[TopupRateObservation]:
    amounts: dict[UUID, dict[UUID, Decimal]] = defaultdict(dict)
    transaction_context: dict[UUID, DatedTopupLegRecord] = {}
    for leg in legs:
        amounts[leg.transaction_id][leg.currency_id] = leg.amount
        transaction_context[leg.transaction_id] = leg

    for transaction_id, currency_amounts in amounts.items():
        leg = transaction_context[transaction_id]
        wallet_amount = currency_amounts.get(wallet_currencies[leg.wallet_id])
        workspace_amount = currency_amounts.get(workspace_currency_id)
        if wallet_amount is not None and workspace_amount is not None and wallet_amount > 0 and workspace_amount > 0:
            yield TopupRateObservation(
                transaction_id, leg.wallet_id, leg.occurred_at, Fraction(workspace_amount) / Fraction(wallet_amount)
            )


def _direct_samples(
    topups: Sequence[TopupRateObservation], date_from: datetime | None
) -> Iterable[tuple[date, Fraction]]:
    return (
        (topup.occurred_at.date(), topup.rate)
        for topup in topups
        if date_from is None or topup.occurred_at >= date_from
    )


def _cross_samples(
    topups: Sequence[TopupRateObservation], fixed: Sequence[FixedRateObservation], date_from: datetime | None
) -> Iterable[tuple[date, Fraction]]:
    topup_by_time = {
        point.occurred_at: point.rate for point in sorted(topups, key=lambda point: (point.occurred_at, point.id))
    }
    fixed_by_time = {
        point.occurred_at: Fraction(point.rate)
        for point in sorted(fixed, key=lambda point: (point.occurred_at, point.id))
    }
    current_topup: Fraction | None = None
    current_fixed: Fraction | None = None
    for occurred_at in sorted(topup_by_time.keys() | fixed_by_time.keys()):
        current_topup = topup_by_time.get(occurred_at, current_topup)
        current_fixed = fixed_by_time.get(occurred_at, current_fixed)
        if current_topup is None or current_fixed is None or (date_from is not None and occurred_at < date_from):
            continue
        yield occurred_at.date(), current_topup / current_fixed


def _daily_points(samples_by_date: dict[date, list[Fraction]]) -> tuple[ExchangeRatePoint, ...]:
    return tuple(
        ExchangeRatePoint(date=point_date, rate=_rounded_rate(sum(samples, Fraction(0)) / len(samples)))
        for point_date, samples in sorted(samples_by_date.items())
    )


def _rounded_rate(rate: Fraction) -> Decimal:
    numerator = rate.numerator * RATE_SCALE
    rounded = (2 * numerator + rate.denominator) // (2 * rate.denominator)
    with localcontext(prec=2 * RATE_MAX_DIGITS):
        return Decimal(rounded).scaleb(-RATE_DECIMAL_PLACES)
