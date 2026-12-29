from collections import defaultdict
from collections.abc import Sequence
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, localcontext
from uuid import UUID

from core.entities import CategoryType, convert_quantity, known_unit_kinds, unit_kind_of
from core.exceptions import ClientError, NotFoundError
from core.protocols.repositories import (
    CurrencyByIdReaderProtocol,
    ExpensePositionAnalyticsReaderProtocol,
    ProductAnalyticsSelectionProtocol,
    WalletCurrencyReaderProtocol,
    WorkspaceCurrencyReaderProtocol,
)
from core.schemas import PositionAggregateRecord, TagFilter
from core.schemas.api import (
    AnalyticsBucketOut,
    PositionAnalyticsOut,
    PositionPricePointOut,
    PositionPriceTotalsOut,
    PositionUnitKindOut,
)

from .analytics_service import (
    INVALID_DATE_RANGE_MESSAGE,
    INVALID_DISPLAY_CURRENCY_MESSAGE,
    WORKSPACE_NOT_FOUND_MESSAGE,
    _round,
)
from .rate_averaging_service import RateAveragingService

EMPTY_SELECTION_MESSAGE = "Нужно указать хотя бы один товар или группу"
INVALID_UNIT_KIND_MESSAGE = "Недопустимая величина единицы измерения"


def _round_price(value: Decimal, decimal_places: int) -> Decimal:
    with localcontext() as context:
        context.prec = max(context.prec, value.adjusted() + decimal_places + 2)
        return _round(value, decimal_places)


def _percent(value: Decimal) -> Decimal:
    with localcontext() as context:
        context.prec = max(context.prec, value.adjusted() + 4)
        return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


class PositionAnalyticsService:
    def __init__(
        self,
        positions: ExpensePositionAnalyticsReaderProtocol,
        groups: ProductAnalyticsSelectionProtocol,
        currencies: CurrencyByIdReaderProtocol,
        wallets: WalletCurrencyReaderProtocol,
        workspaces: WorkspaceCurrencyReaderProtocol,
        rates: RateAveragingService,
    ) -> None:
        self._positions = positions
        self._groups = groups
        self._currencies = currencies
        self._wallets = wallets
        self._workspaces = workspaces
        self._rates = rates

    async def get_positions(
        self,
        workspace_id: UUID,
        *,
        product_ids: Sequence[UUID] | None,
        group_ids: Sequence[UUID] | None,
        mode: str,
        unit_kind: str | None,
        display_currency_id: UUID | None,
        date_from: datetime | None,
        date_to: datetime | None,
        include_excluded: bool,
        wallet_ids: Sequence[UUID] | None,
        category_ids: Sequence[UUID] | None,
        tag_filter: TagFilter | None,
    ) -> PositionAnalyticsOut:
        requested_products = list(product_ids or [])
        requested_groups = list(group_ids or [])
        if not requested_products and not requested_groups:
            raise ClientError(EMPTY_SELECTION_MESSAGE)
        if date_from is not None and date_to is not None and date_from > date_to:
            raise ClientError(INVALID_DATE_RANGE_MESSAGE)

        workspace_currency_id = await self._workspaces.get_currency_id(workspace_id)
        if workspace_currency_id is None:
            raise NotFoundError(WORKSPACE_NOT_FOUND_MESSAGE)
        currency_id_by_wallet = await self._wallets.get_currency_id_by_wallet(workspace_id)
        display_currency_id = display_currency_id if display_currency_id is not None else workspace_currency_id
        if display_currency_id != workspace_currency_id and display_currency_id not in currency_id_by_wallet.values():
            raise ClientError(INVALID_DISPLAY_CURRENCY_MESSAGE)
        display_currency = await self._currencies.get_by_id(display_currency_id)
        if display_currency is None:
            raise ClientError(INVALID_DISPLAY_CURRENCY_MESSAGE)

        found_products = await self._groups.list_product_ids(workspace_id, requested_products)
        found_groups = {group.id for group in await self._groups.list_by_ids(workspace_id, requested_groups)}
        missing = [item for item in requested_products if item not in found_products]
        missing.extend(item for item in requested_groups if item not in found_groups)
        selected = set(found_products)
        if found_groups:
            selected |= await self._groups.list_product_ids_in_groups(workspace_id, list(found_groups))

        rows = await self._positions.aggregate_for_analytics(
            workspace_id,
            list(selected),
            date_from=date_from,
            date_to=date_to,
            wallet_ids=wallet_ids,
            category_ids=category_ids,
            include_excluded=include_excluded,
            tag_filter=tag_filter,
            type=CategoryType.EXPENSE,
        )
        if unit_kind is not None and unit_kind not in known_unit_kinds() | {unit_kind_of(row.unit) for row in rows}:
            raise ClientError(INVALID_UNIT_KIND_MESSAGE)
        needed = {row.currency_id for row in rows} - {display_currency_id}
        rates = (
            await self._rates.average_rates(
                workspace_id,
                display_currency_id,
                needed,
                wallet_id=None,
                include_excluded=include_excluded,
                date_from=date_from,
                date_to=date_to,
            )
            if needed
            else {}
        )
        converted, unconverted = _convert_rows(rows, display_currency_id, rates)
        missing_ids = sorted(set(missing), key=str)
        unconverted_ids = sorted(unconverted, key=str)
        if mode == "sum":
            return PositionAnalyticsOut(
                display_currency_id=display_currency_id,
                unconverted_currencies=unconverted_ids,
                missing_ids=missing_ids,
                mode="sum",
                buckets=_sum_buckets(converted, display_currency.decimal_places),
            )
        return _price_out(
            converted,
            display_currency_id=display_currency_id,
            display_code=display_currency.code,
            decimal_places=display_currency.decimal_places,
            unit_kind=unit_kind,
            unconverted=unconverted_ids,
            missing_ids=missing_ids,
        )


def _convert_rows(
    rows: Sequence[PositionAggregateRecord],
    display_currency_id: UUID,
    rates: dict[UUID, Decimal],
) -> tuple[list[tuple[PositionAggregateRecord, Decimal]], set[UUID]]:
    converted: list[tuple[PositionAggregateRecord, Decimal]] = []
    unconverted: set[UUID] = set()
    for row in rows:
        if row.currency_id == display_currency_id:
            amount = row.amount
        elif row.currency_id in rates:
            amount = row.amount * rates[row.currency_id]
        else:
            unconverted.add(row.currency_id)
            continue
        converted.append((row, amount))
    return converted, unconverted


def _sum_buckets(
    converted: Sequence[tuple[PositionAggregateRecord, Decimal]], decimal_places: int
) -> list[AnalyticsBucketOut]:
    totals: dict[date, Decimal] = defaultdict(lambda: Decimal("0"))
    for row, amount in converted:
        totals[row.day] += amount
    return [
        AnalyticsBucketOut(group_key=day, income=Decimal("0"), expense=_round(amount, decimal_places))
        for day, amount in sorted(totals.items())
    ]


def _price_out(
    converted: Sequence[tuple[PositionAggregateRecord, Decimal]],
    *,
    display_currency_id: UUID,
    display_code: str,
    decimal_places: int,
    unit_kind: str | None,
    unconverted: list[UUID],
    missing_ids: list[UUID],
) -> PositionAnalyticsOut:
    counts: dict[str, int] = defaultdict(int)
    without_unit = 0
    prepared: list[tuple[PositionAggregateRecord, Decimal, str, Decimal]] = []
    for row, amount in converted:
        kind = unit_kind_of(row.unit)
        if kind is None:
            without_unit += row.position_count
            continue
        converted_qty = convert_quantity(row.unit, row.quantity)
        quantity = converted_qty[1] if converted_qty is not None else row.quantity
        counts[kind] += row.position_count
        prepared.append((row, amount, kind, quantity))

    available = [
        PositionUnitKindOut(unit_kind=kind, unit_label=f"{display_code}/{kind}", position_count=count)
        for kind, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    ]
    selected_kind = unit_kind
    if selected_kind is None and available:
        selected_kind = available[0].unit_kind
    other_unit = sum(count for kind, count in counts.items() if kind != selected_kind)

    days: dict[date, tuple[Decimal, Decimal, int]] = {}
    for row, amount, kind, quantity in prepared:
        if kind != selected_kind:
            continue
        current_amount, current_quantity, current_count = days.get(row.day, (Decimal("0"), Decimal("0"), 0))
        days[row.day] = (
            current_amount + amount,
            current_quantity + quantity,
            current_count + row.position_count,
        )

    points: list[PositionPricePointOut] = []
    raw_prices: list[tuple[date, Decimal]] = []
    period_amount = Decimal("0")
    period_quantity = Decimal("0")
    for day, (amount, quantity, count) in sorted(days.items()):
        if quantity == 0:
            continue
        price = amount / quantity
        raw_prices.append((day, price))
        period_amount += amount
        period_quantity += quantity
        points.append(
            PositionPricePointOut(
                date=day,
                price=_round_price(price, decimal_places),
                amount=_round(amount, decimal_places),
                quantity=quantity.normalize(),
                position_count=count,
            )
        )

    totals = None
    if raw_prices:
        min_day, min_price = min(raw_prices, key=lambda item: (item[1], item[0]))
        max_day, max_price = max(raw_prices, key=lambda item: (item[1], -item[0].toordinal()))
        first_price = raw_prices[0][1]
        last_price = raw_prices[-1][1]
        change = None
        if len(raw_prices) > 1 and first_price != 0:
            change = _percent((last_price - first_price) / first_price * Decimal("100"))
        avg = period_amount / period_quantity if period_quantity else Decimal("0")
        totals = PositionPriceTotalsOut(
            min_price=_round_price(min_price, decimal_places),
            min_date=min_day,
            max_price=_round_price(max_price, decimal_places),
            max_date=max_day,
            avg_price=_round_price(avg, decimal_places),
            last_price=_round_price(last_price, decimal_places),
            change_percent=change,
        )

    return PositionAnalyticsOut(
        display_currency_id=display_currency_id,
        unconverted_currencies=unconverted,
        missing_ids=missing_ids,
        mode="price",
        unit_kind=selected_kind,
        unit_label=None if selected_kind is None else f"{display_code}/{selected_kind}",
        available_unit_kinds=available,
        points=points,
        totals=totals,
        unpriced_without_unit=without_unit,
        unpriced_other_unit=other_unit,
    )
