from datetime import datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.entities import Transaction
from core.entities.exchange_rate import ExchangeCurrency, FixedExchangeRate
from core.entities.fixed_rate import FixedRate
from core.exceptions import ConflictError
from core.protocols.fixed_rate import FixedRateFilters
from core.services.exchange_rate_history import ExchangeRateHistoryService
from core.services.fixed_rate import FixedRateService
from core.services.wallet import WalletService
from models import fixed_rates
from repositories.currency import CurrencyRepository
from repositories.exchange_rate import ExchangeRateRepository
from repositories.fixed_rate import FixedRateRepository
from tests.fakes import FixedClock, SequentialIdGenerator
from tests.infrastructure.factories import make_workspace_currency
from tests.infrastructure.test_topup_service import CREATED_AT, leg, make_env


async def test_history_and_converter_read_latest_rate_for_each_owned_wallet_and_target(
    db_session: AsyncSession,
) -> None:
    env = await make_env(db_session)
    target = await make_workspace_currency(db_session)
    another_target = await make_workspace_currency(db_session)
    wallet_without_rate = await env.wallet(env.workspace, env.rub)
    another_workspace = await env.workspace_(await env.user_())
    another_wallet = await env.wallet(another_workspace, env.rub)
    rates = FixedRateRepository(db_session)
    ids = sorted(uuid4() for _ in range(5))
    latest_time = datetime(2026, 11, 15, 0, 5)

    for rate_id, wallet, quote, amount, when in (
        (ids[0], env.rub_wallet, target, "7.1", datetime(2026, 11, 1)),
        (ids[1], env.rub_wallet, target, "7.2", latest_time),
        (ids[2], env.rub_wallet, target, "7.3", latest_time),
        (ids[3], env.rub_wallet, another_target, "0.0000000001", latest_time),
        (ids[4], another_wallet, target, "8.1", latest_time),
    ):
        await rates.add(
            FixedRate(
                id=rate_id, wallet_id=wallet.id, target_currency_id=quote.id, rate=Decimal(amount), occurred_at=when
            )
        )

    filters = FixedRateFilters(
        wallet_id=env.rub_wallet.id,
        source_currency_id=env.rub.id,
        target_currency_id=target.id,
        date_from=datetime(2026, 11, 2),
        date_to=latest_time,
    )
    items, total = await rates.list(env.workspace.id, filters, limit=1, offset=1)
    assert total == 2
    assert [item.id for item in items] == [ids[1]]
    assert await rates.delete(ids[4], env.workspace.id) is False

    reader = ExchangeRateRepository(db_session)
    result = await reader.read_sources(env.workspace.id, env.user.id)
    assert result is not None
    assert {source.wallet.id: set(source.wallet.fixed_rates) for source in result.sources} == {
        env.rub_wallet.id: {
            FixedExchangeRate(ExchangeCurrency(target.id, target.code), Decimal("7.3")),
            FixedExchangeRate(ExchangeCurrency(another_target.id, another_target.code), Decimal("0.0000000001")),
        },
        wallet_without_rate.id: set(),
    }

    assert await rates.delete(ids[2], env.workspace.id) is True
    result = await reader.read_sources(env.workspace.id, env.user.id)
    assert result is not None
    assert any(
        FixedExchangeRate(ExchangeCurrency(target.id, target.code), Decimal("7.2")) in source.wallet.fixed_rates
        for source in result.sources
        if source.wallet.id == env.rub_wallet.id
    )


async def test_source_wallet_is_protected_but_workspace_deletion_cascades_to_fixed_rates(
    db_session: AsyncSession,
) -> None:
    env = await make_env(db_session)
    target = await make_workspace_currency(db_session)
    rates = FixedRateRepository(db_session)
    currencies = CurrencyRepository(db_session)
    service = FixedRateService(rates, env.wallets, env.workspaces, currencies, SequentialIdGenerator())
    wallet_service = WalletService(
        env.wallets,
        currencies,
        [env.transactions, rates],
        FixedClock(),
        SequentialIdGenerator(),
        env.categories,
        env.workspaces,
    )
    rate = await service.create(
        env.workspace.id,
        wallet_id=env.rub_wallet.id,
        target_currency_id=target.id,
        rate=Decimal("7.2"),
        occurred_at=datetime(2026, 11, 30, 13, 45),
    )

    with pytest.raises(ConflictError, match="ручные курсы"):
        await wallet_service.update_wallet(
            env.rub_wallet.id, env.workspace.id, name="Кошелёк", icon="wallet", currency_id=target.id
        )
    with pytest.raises(ConflictError, match="Последнее подключение"):
        await wallet_service.delete_wallet(env.rub_wallet.id, env.workspace.id)

    assert await env.workspaces.delete(env.workspace.id, env.user.id) is True
    assert (await db_session.execute(select(fixed_rates.c.id).where(fixed_rates.c.id == rate.id))).first() is None


async def test_read_target_includes_latest_baseline_and_isolates_workspaces(db_session: AsyncSession) -> None:
    env = await make_env(db_session)
    target = await make_workspace_currency(db_session)
    foreign_workspace = await env.workspace_(await env.user_())
    wallet_without_rate = await env.wallet(env.workspace, env.rub)
    rates = FixedRateRepository(db_session)
    before = datetime(2026, 11, 29, 16, 45)
    during = datetime(2026, 11, 30, 13, 45)
    past_low, past_high = sorted((uuid4(), uuid4()))
    current_id = uuid4()
    for rate_id, occurred_at, rate in (
        (past_low, before, "4"),
        (past_high, before, "5"),
        (current_id, during, "2"),
        (uuid4(), datetime(2026, 12, 1), "3"),
    ):
        await rates.add(
            FixedRate(
                id=rate_id,
                wallet_id=env.rub_wallet.id,
                target_currency_id=target.id,
                rate=Decimal(rate),
                occurred_at=occurred_at,
            )
        )

    observations = await rates.read_target(
        env.workspace.id, target.id, wallet_id=None, date_from=during, date_to=during
    )
    assert observations is not None
    assert {point.id for point in observations} == {past_high, current_id}
    empty = await rates.read_target(
        env.workspace.id, target.id, wallet_id=wallet_without_rate.id, date_from=None, date_to=None
    )
    assert empty == []
    assert (
        await rates.read_target(foreign_workspace.id, target.id, wallet_id=None, date_from=None, date_to=None) is None
    )


async def test_cross_history_uses_latest_usable_topup_before_range(db_session: AsyncSession) -> None:
    env = await make_env(db_session)
    target = await make_workspace_currency(db_session)
    rates = FixedRateRepository(db_session)
    history = ExchangeRateHistoryService(env.transactions, rates, env.wallets, env.workspaces)
    occurred_at = datetime(2026, 11, 28, 12)
    open_date = datetime(2026, 11, 30, 12)
    for expense_at in (occurred_at, open_date):
        await env.transactions.add(
            Transaction(
                id=uuid4(),
                workspace_id=env.workspace.id,
                wallet_id=env.rub_wallet.id,
                category_id=env.expense.id,
                legs=(leg(env.rub, "1"),),
                occurred_at=expense_at,
                created_at=CREATED_AT,
            )
        )
    low, high = sorted((uuid4(), uuid4()))
    for transaction_id, at, legs, excluded in (
        (high, occurred_at, (leg(env.cny, "120"), leg(env.rub, "6")), False),
        (low, occurred_at, (leg(env.cny, "130"), leg(env.rub, "13")), False),
        (uuid4(), datetime(2026, 11, 29, 12), (leg(env.rub, "6"),), False),
        (uuid4(), datetime(2026, 11, 29, 16), (leg(env.cny, "30"), leg(env.rub, "1")), True),
    ):
        await env.transactions.add(
            Transaction(
                id=transaction_id,
                workspace_id=env.workspace.id,
                wallet_id=env.rub_wallet.id,
                category_id=env.income.id,
                legs=legs,
                occurred_at=at,
                exclude_from_analytics=excluded,
                created_at=CREATED_AT,
            )
        )
    await rates.add(
        FixedRate(
            id=uuid4(),
            wallet_id=env.rub_wallet.id,
            target_currency_id=target.id,
            rate=Decimal("2"),
            occurred_at=open_date,
        )
    )

    for include_excluded, expected in ((False, Decimal("10")), (True, Decimal("15"))):
        result = await history.get_history(
            env.workspace.id,
            base_currency_id=target.id,
            date_from=open_date,
            date_to=open_date,
            include_excluded=include_excluded,
        )
        assert [(point.date, point.rate) for point in result.points] == [(open_date.date(), expected)]
        assert result.wallet_points == {env.rub_wallet.id: result.points}
