import asyncio
from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from alembic import command
from sqlalchemy import insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from core.entities import (
    Category,
    CategoryType,
    Currency,
    Transaction,
    TransactionLeg,
    User,
    Wallet,
    Workspace,
)
from core.entities.fixed_rate import FixedRate
from core.exceptions import ConflictError
from core.protocols.exchange_rate_history_reader import TopupHistoryBaseline
from models import (
    categories as categories_table,
)
from models import (
    fixed_rates as fixed_rates_table,
)
from models import (
    transactions as transactions_table,
)
from models import (
    wallets as wallets_table,
)
from models import (
    workspace_wallets as workspace_wallets_table,
)
from repositories.category import CategoryRepository
from repositories.currency import CurrencyRepository
from repositories.exchange_rate import ExchangeRateRepository
from repositories.fixed_rate import FixedRateRepository
from repositories.transaction import TransactionRepository
from repositories.user import UserRepository
from repositories.wallet import WalletRepository
from repositories.workspace import WorkspaceRepository
from tests.infrastructure.database import alembic_config, run_sql, upgrade_to_head

pytestmark = pytest.mark.infrastructure

CREATED_AT = datetime(2026, 12, 1, tzinfo=UTC)
PREVIOUS_REVISION = "20261207_0020"
TARGET_REVISION = "20261209_0021"


async def _make_currency(session: AsyncSession, prefix: str) -> Currency:
    currency = Currency(id=uuid4(), code=f"{prefix}{uuid4().hex[:5].upper()}", name=prefix, decimal_places=2)
    await CurrencyRepository(session).upsert_many([currency])
    return currency


async def _make_user(session: AsyncSession) -> User:
    user = User(
        id=uuid4(),
        email=f"{uuid4()}@example.com",
        password_hash="x",
        token_version=0,
        created_at=CREATED_AT,
    )
    return await UserRepository(session).add(user)


async def _make_workspace(session: AsyncSession, user_id, currency_id, name: str = "WS") -> Workspace:
    return await WorkspaceRepository(session).add(
        Workspace(id=uuid4(), user_id=user_id, name=name, currency_id=currency_id, created_at=CREATED_AT)
    )


async def _make_category(session: AsyncSession, workspace_id, category_type: CategoryType, name: str) -> Category:
    return await CategoryRepository(session).add(
        Category(
            id=uuid4(),
            workspace_id=workspace_id,
            type=category_type,
            name=name,
            icon="wallet",
            created_at=CREATED_AT,
        )
    )


def test_migration_0021_preserves_wallets_links_auto_topup_and_guards_downgrade(prepared_database: None) -> None:
    command.downgrade(alembic_config(), PREVIOUS_REVISION)
    user_id, rub_id, cny_id = uuid4(), uuid4(), uuid4()
    ws1_id, ws2_id = uuid4(), uuid4()
    inc_id, wallet_id, tx_id = uuid4(), uuid4(), uuid4()
    try:
        asyncio.run(
            run_sql(
                (
                    "INSERT INTO users (id, email, password_hash, token_version, created_at) "
                    "VALUES ($1, $2, 'x', 0, $3)",
                    (user_id, f"{user_id}@example.com", CREATED_AT),
                ),
                (
                    "INSERT INTO currencies (id, code, name, decimal_places) VALUES ($1, $2, 'RUB', 2)",
                    (rub_id, f"R{uuid4().hex[:7].upper()}"),
                ),
                (
                    "INSERT INTO currencies (id, code, name, decimal_places) VALUES ($1, $2, 'CNY', 2)",
                    (cny_id, f"C{uuid4().hex[:7].upper()}"),
                ),
                (
                    "INSERT INTO workspaces (id, user_id, name, currency_id, created_at) "
                    "VALUES ($1, $2, 'W1', $3, $4)",
                    (ws1_id, user_id, rub_id, CREATED_AT),
                ),
                (
                    "INSERT INTO workspaces (id, user_id, name, currency_id, created_at) "
                    "VALUES ($1, $2, 'W2', $3, $4)",
                    (ws2_id, user_id, rub_id, CREATED_AT),
                ),
                (
                    "INSERT INTO categories (id, workspace_id, type, name, icon, created_at) "
                    "VALUES ($1, $2, 'income', 'Пополнение', 'wallet', $3)",
                    (inc_id, ws1_id, CREATED_AT),
                ),
                (
                    "INSERT INTO wallets (id, workspace_id, name, icon, currency_id, auto_topup_category_id, "
                    "created_at) VALUES ($1, $2, 'Alipay', 'wallet', $3, $4, $5)",
                    (wallet_id, ws1_id, cny_id, inc_id, CREATED_AT),
                ),
                (
                    "INSERT INTO transactions (id, workspace_id, wallet_id, category_id, occurred_at, created_at) "
                    "VALUES ($1, $2, $3, $4, $5, $6)",
                    (tx_id, ws1_id, wallet_id, inc_id, datetime(2026, 12, 5, 12, 0), CREATED_AT),
                ),
                (
                    "INSERT INTO transaction_legs (transaction_id, currency_id, amount) VALUES ($1, $2, $3)",
                    (tx_id, cny_id, Decimal("100.00")),
                ),
            )
        )

        command.upgrade(alembic_config(), TARGET_REVISION)

        wallet_rows, link_rows, tx_rows, leg_rows = asyncio.run(
            run_sql(
                ("SELECT id, user_id, base_currency_id, currency_id FROM wallets WHERE id = $1", (wallet_id,)),
                (
                    "SELECT workspace_id, wallet_id, auto_topup_category_id FROM workspace_wallets "
                    "WHERE wallet_id = $1",
                    (wallet_id,),
                ),
                ("SELECT id, workspace_id, category_id, is_rate_only FROM transactions WHERE id = $1", (tx_id,)),
                (
                    "SELECT transaction_id, currency_id, amount FROM transaction_legs WHERE transaction_id = $1",
                    (tx_id,),
                ),
            )
        )
        assert [(r["id"], r["user_id"], r["base_currency_id"], r["currency_id"]) for r in wallet_rows] == [
            (wallet_id, user_id, rub_id, cny_id)
        ]
        assert [(r["workspace_id"], r["wallet_id"], r["auto_topup_category_id"]) for r in link_rows] == [
            (ws1_id, wallet_id, inc_id)
        ]
        assert [(r["id"], r["workspace_id"], r["category_id"], r["is_rate_only"]) for r in tx_rows] == [
            (tx_id, ws1_id, inc_id, False)
        ]
        assert [(r["transaction_id"], r["currency_id"], r["amount"]) for r in leg_rows] == [
            (tx_id, cny_id, Decimal("100.00"))
        ]

        # Подключаем кошелёк ко второму воркспейсу: откат должен быть запрещён
        asyncio.run(
            run_sql(
                (
                    "INSERT INTO workspace_wallets (workspace_id, wallet_id, auto_topup_category_id) "
                    "VALUES ($1, $2, NULL)",
                    (ws2_id, wallet_id),
                )
            )
        )
        with pytest.raises(Exception, match="Откат невозможен"):
            command.downgrade(alembic_config(), PREVIOUS_REVISION)

        # Убираем вторую связь — откат успешен и возвращает прежние столбцы wallets
        asyncio.run(
            run_sql(
                ("DELETE FROM workspace_wallets WHERE workspace_id = $1 AND wallet_id = $2", (ws2_id, wallet_id)),
            )
        )
        command.downgrade(alembic_config(), PREVIOUS_REVISION)
        (restored,) = asyncio.run(
            run_sql(
                ("SELECT id, workspace_id, auto_topup_category_id FROM wallets WHERE id = $1", (wallet_id,)),
            )
        )
        assert [(r["id"], r["workspace_id"], r["auto_topup_category_id"]) for r in restored] == [
            (wallet_id, ws1_id, inc_id)
        ]
    finally:
        upgrade_to_head()
        asyncio.run(
            run_sql(
                ("DELETE FROM users WHERE id = $1", (user_id,)),
                ("DELETE FROM currencies WHERE id IN ($1, $2)", (rub_id, cny_id)),
            )
        )


async def test_workspace_wallet_constraints_and_rate_only_check(db_session: AsyncSession) -> None:
    user = await _make_user(db_session)
    rub = await _make_currency(db_session, "RUB")
    cny = await _make_currency(db_session, "CNY")
    ws1 = await _make_workspace(db_session, user.id, rub.id, "WS1")
    ws2 = await _make_workspace(db_session, user.id, rub.id, "WS2")
    inc1 = await _make_category(db_session, ws1.id, CategoryType.INCOME, "Доход 1")
    exp2 = await _make_category(db_session, ws2.id, CategoryType.EXPENSE, "Расход 2")

    wallets = WalletRepository(db_session)
    wallet = await wallets.add(
        Wallet(
            id=uuid4(), workspace_id=ws1.id, name="Alipay", icon="wallet", currency_id=cny.id, created_at=CREATED_AT
        )
    )
    await db_session.flush()

    # Чужая категория из ws1 при привязке к ws2 нарушает fk_workspace_wallets_auto_topup_category_scope
    with pytest.raises(IntegrityError):
        async with db_session.begin_nested():
            await db_session.execute(
                insert(workspace_wallets_table).values(
                    workspace_id=ws2.id, wallet_id=wallet.id, auto_topup_category_id=inc1.id
                )
            )

    # Расходная категория нарушает fk_workspace_wallets_auto_topup_category_scope
    with pytest.raises(IntegrityError):
        async with db_session.begin_nested():
            await db_session.execute(
                insert(workspace_wallets_table).values(
                    workspace_id=ws2.id, wallet_id=wallet.id, auto_topup_category_id=exp2.id
                )
            )

    # Повторное подключение к тому же воркспейсу → ConflictError
    with pytest.raises(ConflictError):
        async with db_session.begin_nested():
            await wallets.attach(wallet.id, ws1.id, auto_topup_category_id=None)

    # CHECK ck_transactions_rate_only_scope: is_rate_only=True запрещает workspace_id/category_id
    with pytest.raises(IntegrityError):
        async with db_session.begin_nested():
            await db_session.execute(
                insert(transactions_table).values(
                    id=uuid4(),
                    workspace_id=ws1.id,
                    wallet_id=wallet.id,
                    category_id=None,
                    is_rate_only=True,
                    occurred_at=datetime(2026, 12, 10, 12),
                    created_at=CREATED_AT,
                )
            )

    # CHECK ck_transactions_rate_only_scope: is_rate_only=False запрещает NULL workspace_id
    with pytest.raises(IntegrityError):
        async with db_session.begin_nested():
            await db_session.execute(
                insert(transactions_table).values(
                    id=uuid4(),
                    workspace_id=None,
                    wallet_id=wallet.id,
                    category_id=inc1.id,
                    is_rate_only=False,
                    occurred_at=datetime(2026, 12, 10, 12),
                    created_at=CREATED_AT,
                )
            )


async def test_available_wallets_filters_deduplicates_and_isolates_owner(db_session: AsyncSession) -> None:
    owner = await _make_user(db_session)
    other = await _make_user(db_session)
    rub = await _make_currency(db_session, "RUB")
    usd = await _make_currency(db_session, "USD")
    cny = await _make_currency(db_session, "CNY")

    ws1 = await _make_workspace(db_session, owner.id, rub.id, "WS1")
    ws2 = await _make_workspace(db_session, owner.id, rub.id, "WS2")
    ws3 = await _make_workspace(db_session, owner.id, rub.id, "WS3")
    ws_usd = await _make_workspace(db_session, owner.id, usd.id, "WS USD")
    ws_other = await _make_workspace(db_session, other.id, rub.id, "Other")

    wallets = WalletRepository(db_session)
    shared = await wallets.add(
        Wallet(
            id=uuid4(), workspace_id=ws1.id, name="Alipay", icon="wallet", currency_id=cny.id, created_at=CREATED_AT
        )
    )
    await wallets.attach(shared.id, ws2.id, auto_topup_category_id=None)
    await wallets.add(
        Wallet(
            id=uuid4(), workspace_id=ws_usd.id, name="USD", icon="wallet", currency_id=cny.id, created_at=CREATED_AT
        )
    )
    await wallets.add(
        Wallet(
            id=uuid4(),
            workspace_id=ws_other.id,
            name="Alien",
            icon="wallet",
            currency_id=cny.id,
            created_at=CREATED_AT,
        )
    )
    await db_session.flush()

    # Для ws3 общий кошелёк (подключён к ws1 и ws2) возвращается ровно 1 раз с workspace_count=2
    assert await wallets.count_available(ws3.id) == 1
    items = await wallets.list_available(ws3.id, limit=20, offset=0)
    assert [(item.id, item.workspace_count, item.auto_topup_category_id) for item in items] == [(shared.id, 2, None)]

    # Для ws1 (уже подключён) и ws_usd (другая основная валюта) список пуст
    assert await wallets.count_available(ws1.id) == 0
    assert await wallets.list_available(ws_usd.id, limit=20, offset=0) == []


async def test_shared_rates_respect_usage_period_detach_preserves_rate_only_and_workspace_delete(
    db_session: AsyncSession,
) -> None:
    user = await _make_user(db_session)
    rub = await _make_currency(db_session, "RUB")
    cny = await _make_currency(db_session, "CNY")
    usd = await _make_currency(db_session, "USD")

    ws1 = await _make_workspace(db_session, user.id, rub.id, "WS1")
    ws2 = await _make_workspace(db_session, user.id, rub.id, "WS2")
    ws3 = await _make_workspace(db_session, user.id, rub.id, "WS3")
    inc1 = await _make_category(db_session, ws1.id, CategoryType.INCOME, "Доход 1")
    exp1 = await _make_category(db_session, ws1.id, CategoryType.EXPENSE, "Расход 1")
    exp2 = await _make_category(db_session, ws2.id, CategoryType.EXPENSE, "Расход 2")
    exp3 = await _make_category(db_session, ws3.id, CategoryType.EXPENSE, "Расход 3")

    wallets = WalletRepository(db_session)
    txs = TransactionRepository(db_session)
    fixed_rates = FixedRateRepository(db_session)
    exchange_rates = ExchangeRateRepository(db_session)

    shared_wallet = await wallets.add(
        Wallet(
            id=uuid4(),
            workspace_id=ws1.id,
            name="Alipay",
            icon="wallet",
            currency_id=cny.id,
            auto_topup_category_id=inc1.id,
            created_at=CREATED_AT,
        )
    )
    solo_wallet = await wallets.add(
        Wallet(id=uuid4(), workspace_id=ws1.id, name="Solo", icon="wallet", currency_id=rub.id, created_at=CREATED_AT)
    )
    await wallets.attach(shared_wallet.id, ws2.id, auto_topup_category_id=None)
    await wallets.attach(shared_wallet.id, ws3.id, auto_topup_category_id=None)

    # Расходы в ws2 задают период использования 10..15 дек
    await txs.add(
        Transaction(
            id=uuid4(),
            workspace_id=ws2.id,
            wallet_id=shared_wallet.id,
            category_id=exp2.id,
            legs=(TransactionLeg(currency_id=cny.id, amount=Decimal("5")),),
            occurred_at=datetime(2026, 12, 10, 9),
            created_at=CREATED_AT,
        )
    )
    await txs.add(
        Transaction(
            id=uuid4(),
            workspace_id=ws2.id,
            wallet_id=shared_wallet.id,
            category_id=exp2.id,
            legs=(TransactionLeg(currency_id=cny.id, amount=Decimal("5")),),
            occurred_at=datetime(2026, 12, 15, 18),
            created_at=CREATED_AT,
        )
    )
    # Расход в ws3 — 12 дек
    await txs.add(
        Transaction(
            id=uuid4(),
            workspace_id=ws3.id,
            wallet_id=shared_wallet.id,
            category_id=exp3.id,
            legs=(TransactionLeg(currency_id=cny.id, amount=Decimal("3")),),
            occurred_at=datetime(2026, 12, 12, 14),
            created_at=CREATED_AT,
        )
    )

    # В ws1: пополнение вне периода ws2 (5 дек), обычное пополнение внутри периода (11 дек),
    # и расход + связанное автопополнение (12 дек)
    topup_early = await txs.add(
        Transaction(
            id=uuid4(),
            workspace_id=ws1.id,
            wallet_id=shared_wallet.id,
            category_id=inc1.id,
            legs=(
                TransactionLeg(currency_id=rub.id, amount=Decimal("90")),
                TransactionLeg(currency_id=cny.id, amount=Decimal("10")),
            ),
            occurred_at=datetime(2026, 12, 5, 12),
            created_at=CREATED_AT,
        )
    )
    topup_mid = await txs.add(
        Transaction(
            id=uuid4(),
            workspace_id=ws1.id,
            wallet_id=shared_wallet.id,
            category_id=inc1.id,
            legs=(
                TransactionLeg(currency_id=rub.id, amount=Decimal("120")),
                TransactionLeg(currency_id=cny.id, amount=Decimal("10")),
            ),
            occurred_at=datetime(2026, 12, 11, 12),
            created_at=CREATED_AT,
        )
    )
    ws1_expense = await txs.add(
        Transaction(
            id=uuid4(),
            workspace_id=ws1.id,
            wallet_id=shared_wallet.id,
            category_id=exp1.id,
            legs=(TransactionLeg(currency_id=cny.id, amount=Decimal("10")),),
            occurred_at=datetime(2026, 12, 12, 12),
            created_at=CREATED_AT,
        )
    )
    linked_auto_topup = await txs.add(
        Transaction(
            id=uuid4(),
            workspace_id=ws1.id,
            wallet_id=shared_wallet.id,
            category_id=inc1.id,
            legs=(
                TransactionLeg(currency_id=rub.id, amount=Decimal("140")),
                TransactionLeg(currency_id=cny.id, amount=Decimal("10")),
            ),
            occurred_at=datetime(2026, 12, 12, 12),
            linked_expense_id=ws1_expense.id,
            created_at=CREATED_AT,
        )
    )
    fixed = await fixed_rates.add(
        FixedRate(
            id=uuid4(),
            wallet_id=shared_wallet.id,
            target_currency_id=usd.id,
            rate=Decimal("7.1"),
            occurred_at=datetime(2026, 12, 12, 10),
        )
    )
    await db_session.flush()

    # ws2 видит только пополнения внутри своего периода [10..15 дек], без 5 дек
    rate_legs = await txs.list_topup_legs_for_rates(ws2.id, wallet_id=shared_wallet.id)
    assert {leg.transaction_id for leg in rate_legs} == {topup_mid.id, linked_auto_topup.id}

    # Baseline при пустом пересечении (запрос 16..20 дек при периоде 10..15 дек) возвращает пусто
    empty_baseline = await txs.list_dated_topup_legs(
        ws2.id,
        date_from=datetime(2026, 12, 16, 0),
        date_to=datetime(2026, 12, 20, 23, 59),
        baseline=TopupHistoryBaseline(workspace_currency_id=rub.id, wallet_currencies={shared_wallet.id: cny.id}),
    )
    assert empty_baseline == []

    # Конвертер в ws2 получает последнее пополнение внутри периода ws2 (12 дек: 140 / 10)
    sources = await exchange_rates.read_sources(ws2.id, user.id)
    assert sources is not None
    assert sources.sources[0].wallet.rate is not None
    assert sources.sources[0].wallet.rate.workspace_amount == Decimal("140")

    # Удаление ws1: одиночный кошелёк удалён, общий кошелёк и его пополнения сохранены как is_rate_only,
    # а локальный расход ws1 удалён без каскадного уничтожения linked_auto_topup
    assert await WorkspaceRepository(db_session).delete(ws1.id, user.id) is True
    await db_session.flush()

    assert (
        await db_session.execute(select(wallets_table.c.id).where(wallets_table.c.id == solo_wallet.id))
    ).first() is None
    assert (
        await db_session.execute(select(wallets_table.c.id).where(wallets_table.c.id == shared_wallet.id))
    ).first() is not None
    assert (
        await db_session.execute(select(fixed_rates_table.c.id).where(fixed_rates_table.c.id == fixed.id))
    ).first() is not None
    assert (
        await db_session.execute(select(transactions_table.c.id).where(transactions_table.c.id == ws1_expense.id))
    ).first() is None

    retained = (
        await db_session.execute(
            select(
                transactions_table.c.id,
                transactions_table.c.is_rate_only,
                transactions_table.c.workspace_id,
                transactions_table.c.category_id,
                transactions_table.c.linked_expense_id,
            ).where(transactions_table.c.id.in_([topup_early.id, topup_mid.id, linked_auto_topup.id]))
        )
    ).all()
    assert len(retained) == 3
    for row in retained:
        assert row.is_rate_only is True
        assert row.workspace_id is None
        assert row.category_id is None
        assert row.linked_expense_id is None

    # is_rate_only по-прежнему участвуют в курсах ws2, но скрыты от обычного CRUD и аналитики доходов
    assert {leg.transaction_id for leg in await txs.list_topup_legs_for_rates(ws2.id, wallet_id=shared_wallet.id)} == {
        topup_mid.id,
        linked_auto_topup.id,
    }
    assert await txs.get_by_id(topup_mid.id, ws2.id) is None
    assert (
        await txs.count(ws2.id, wallet_id=None, category_id=None, type=None, date_from=None, date_to=None) == 2
    )  # только 2 расхода ws2

    # Отключение непоследней связи (ws2): расходы ws2 удаляются, кошелёк остаётся в ws3 с workspace_count=1
    assert await wallets.delete(shared_wallet.id, ws2.id) is True
    await db_session.flush()
    assert await txs.count(ws2.id, wallet_id=None, category_id=None, type=None, date_from=None, date_to=None) == 0
    remaining = await wallets.get_by_id(shared_wallet.id, ws3.id)
    assert remaining is not None
    assert remaining.workspace_count == 1
    assert {leg.transaction_id for leg in await txs.list_topup_legs_for_rates(ws3.id, wallet_id=shared_wallet.id)} == {
        linked_auto_topup.id
    }

    # Удаление последнего подключения (ws3) полностью удаляет кошелёк, is_rate_only пополнения и fixed_rates
    assert await wallets.delete(shared_wallet.id, ws3.id) is True
    await db_session.flush()
    assert (
        await db_session.execute(select(wallets_table.c.id).where(wallets_table.c.id == shared_wallet.id))
    ).first() is None
    assert (
        await db_session.execute(
            select(transactions_table.c.id).where(transactions_table.c.wallet_id == shared_wallet.id)
        )
    ).all() == []
    assert (
        await db_session.execute(select(fixed_rates_table.c.id).where(fixed_rates_table.c.id == fixed.id))
    ).first() is None
    assert (
        await db_session.execute(select(categories_table.c.id).where(categories_table.c.id == inc1.id))
    ).first() is None
