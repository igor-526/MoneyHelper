import asyncio
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from sqlalchemy import delete, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from core.entities import (
    Category,
    CategoryType,
    Currency,
    ExpensePositionUnit,
    Transaction,
    TransactionLeg,
    User,
    Wallet,
    Workspace,
)
from core.exceptions import ClientError, NotFoundError
from core.schemas.api import ExpensePositionInput, ExpensePositionUpdate, TransactionOut
from core.services import OperationBatchService, OperationKindService
from depends.services import get_transaction_service
from models import currencies as currencies_table
from models import expense_positions as expense_positions_table
from models import transaction_legs as transaction_legs_table
from models import users as users_table
from repositories import (
    CategoryRepository,
    CurrencyRepository,
    ExpensePositionRepository,
    FileRepository,
    TransactionFileRepository,
    TransactionRepository,
    UserRepository,
    WalletRepository,
    WorkspaceRepository,
)
from utils.s3 import S3UrlBuilder

pytestmark = pytest.mark.infrastructure

CREATED_AT = datetime(2026, 1, 1, tzinfo=UTC)


class Environment:
    """Сервис расходов на настоящих репозиториях: воркспейс в CNY, кошельки в CNY и RUB."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.transactions = TransactionRepository(session)
        self.categories = CategoryRepository(session)
        self.wallets = WalletRepository(session)
        self.workspaces = WorkspaceRepository(session)
        self.files = FileRepository(session)
        self.transaction_files = TransactionFileRepository(session)
        self.url_builder = S3UrlBuilder("http://localhost:9000/moneyhelper")
        self.service = get_transaction_service(
            self.transactions,
            self.wallets,
            self.categories,
            CurrencyRepository(session),
            self.workspaces,
            file_reader=self.files,
            transaction_files=self.transaction_files,
            positions=ExpensePositionRepository(session),
            url_builder=self.url_builder,
        )

    async def setup(self) -> None:
        currencies = CurrencyRepository(self.session)
        self.cny = Currency(id=uuid4(), code=f"C{uuid4().hex[:8].upper()}", name="CNY", decimal_places=2)
        self.rub = Currency(id=uuid4(), code=f"R{uuid4().hex[:8].upper()}", name="RUB", decimal_places=2)
        await currencies.upsert_many([self.cny, self.rub])
        self.user = await self.user_()
        self.workspace = await self.workspace_(self.user)
        self.cny_wallet = await self.wallet(self.workspace, self.cny)
        self.rub_wallet = await self.wallet(self.workspace, self.rub)
        self.income = await self.category(self.workspace, CategoryType.INCOME)
        self.expense = await self.category(self.workspace, CategoryType.EXPENSE)

    async def user_(self) -> User:
        user = User(
            id=uuid4(), email=f"{uuid4()}@example.com", password_hash="hashed", token_version=0, created_at=CREATED_AT
        )
        await UserRepository(self.session).add(user)
        await self.session.flush()
        return user

    async def workspace_(self, user: User) -> Workspace:
        workspace = Workspace(
            id=uuid4(), user_id=user.id, name="Воркспейс", currency_id=self.cny.id, created_at=CREATED_AT
        )
        await self.workspaces.add(workspace)
        await self.session.flush()
        return workspace

    async def wallet(self, workspace: Workspace, currency: Currency) -> Wallet:
        wallet = await self.wallets.add(
            Wallet(
                id=uuid4(),
                workspace_id=workspace.id,
                name="Кошелёк",
                icon="wallet",
                currency_id=currency.id,
                created_at=CREATED_AT,
            )
        )
        await self.session.flush()
        return wallet

    async def category(self, workspace: Workspace, type: CategoryType) -> Category:
        category = await self.categories.add(
            Category(
                id=uuid4(),
                workspace_id=workspace.id,
                type=type,
                name=f"Категория {uuid4()}",
                icon="wallet",
                created_at=CREATED_AT,
            )
        )
        await self.session.flush()
        return category


def leg(currency: Currency, amount: str) -> TransactionLeg:
    return TransactionLeg(currency_id=currency.id, amount=Decimal(amount))


async def make_env(db_session: AsyncSession) -> Environment:
    env = Environment(db_session)
    await env.setup()
    return env


async def create_expense(
    env: Environment,
    wallet: Wallet,
    amount: str = "10",
    *,
    category_id: UUID | None = None,
    occurred_at: datetime | None = None,
    comment: str | None = None,
) -> Transaction:
    return await env.service.create_transaction(
        env.workspace.id,
        wallet_id=wallet.id,
        category_id=category_id if category_id is not None else env.expense.id,
        amount=Decimal(amount),
        occurred_at=occurred_at,
        comment=comment,
    )


async def test_expense_is_stored_with_single_leg_in_wallet_currency(db_session: AsyncSession) -> None:
    env = await make_env(db_session)

    expense = await create_expense(env, env.rub_wallet, "99.50", comment="Обед")

    stored = await env.service.get_transaction(expense.id, env.workspace.id)
    assert stored.legs == (leg(env.rub, "99.50"),)
    assert stored.comment == "Обед"
    leg_count = (
        await db_session.execute(
            select(func.count())
            .select_from(transaction_legs_table)
            .where(transaction_legs_table.c.transaction_id == expense.id)
        )
    ).scalar_one()
    assert leg_count == 1


async def test_income_category_is_rejected_and_nothing_is_stored(db_session: AsyncSession) -> None:
    env = await make_env(db_session)

    with pytest.raises(ClientError):
        await create_expense(env, env.cny_wallet, category_id=env.income.id)

    _, total = await env.service.list_transactions(
        env.workspace.id, wallet_id=None, category_id=None, date_from=None, date_to=None, limit=20, offset=0
    )
    assert total == 0


async def test_update_moves_expense_to_other_wallet_currency(db_session: AsyncSession) -> None:
    env = await make_env(db_session)
    expense = await create_expense(env, env.rub_wallet, "10")

    updated = await env.service.update_transaction(
        expense.id,
        env.workspace.id,
        wallet_id=env.cny_wallet.id,
        category_id=env.expense.id,
        amount=Decimal("5"),
        occurred_at=None,
    )

    assert updated.legs == (leg(env.cny, "5"),)


async def test_list_filters_wallet_category_dates_and_paginates(db_session: AsyncSession) -> None:
    env = await make_env(db_session)
    other_category = await env.category(env.workspace, CategoryType.EXPENSE)
    await create_expense(env, env.rub_wallet, "1", occurred_at=datetime(2026, 3, 1))
    await create_expense(env, env.cny_wallet, "2", occurred_at=datetime(2026, 4, 1))
    await create_expense(env, env.cny_wallet, "3", category_id=other_category.id, occurred_at=datetime(2026, 5, 1))

    async def listing(**filters):  # type: ignore[no-untyped-def]
        params = {
            "wallet_id": None,
            "category_id": None,
            "date_from": None,
            "date_to": None,
            "limit": 20,
            "offset": 0,
        } | filters
        return await env.service.list_transactions(env.workspace.id, **params)

    _, total_all = await listing()
    by_wallet, total_wallet = await listing(wallet_id=env.cny_wallet.id)
    by_category, _ = await listing(category_id=other_category.id)
    by_dates, _ = await listing(date_from=datetime(2026, 3, 15), date_to=datetime(2026, 4, 15))
    page, total_page = await listing(limit=1, offset=1)

    assert total_all == 3
    assert total_wallet == 2
    assert [item.legs[0].amount for item in by_wallet] == [Decimal("3"), Decimal("2")]
    assert [item.legs[0].amount for item in by_category] == [Decimal("3")]
    assert [item.legs[0].amount for item in by_dates] == [Decimal("2")]
    assert [item.legs[0].amount for item in page] == [Decimal("2")]
    assert total_page == 3


async def test_list_does_not_contain_income_and_other_workspaces(db_session: AsyncSession) -> None:
    env = await make_env(db_session)
    await create_expense(env, env.cny_wallet, "1")
    other_workspace = await env.workspace_(env.user)
    other_wallet = await env.wallet(other_workspace, env.cny)
    other_category = await env.category(other_workspace, CategoryType.EXPENSE)
    await env.service.create_transaction(
        other_workspace.id,
        wallet_id=other_wallet.id,
        category_id=other_category.id,
        amount=Decimal("7"),
        occurred_at=None,
    )

    items, total = await env.service.list_transactions(
        env.workspace.id, wallet_id=None, category_id=None, date_from=None, date_to=None, limit=20, offset=0
    )

    assert total == 1
    assert [item.legs[0].amount for item in items] == [Decimal("1")]


async def test_foreign_workspace_expense_is_not_found(db_session: AsyncSession) -> None:
    env = await make_env(db_session)
    expense = await create_expense(env, env.cny_wallet)

    with pytest.raises(NotFoundError):
        await env.service.get_transaction(expense.id, uuid4())


async def test_delete_removes_expense_and_legs(db_session: AsyncSession) -> None:
    env = await make_env(db_session)
    expense = await create_expense(env, env.cny_wallet)

    await env.service.delete_transaction(expense.id, env.workspace.id)

    with pytest.raises(NotFoundError):
        await env.service.get_transaction(expense.id, env.workspace.id)
    leg_count = (
        await db_session.execute(
            select(func.count())
            .select_from(transaction_legs_table)
            .where(transaction_legs_table.c.transaction_id == expense.id)
        )
    ).scalar_one()
    assert leg_count == 0


async def test_auto_topup_lifecycle_on_real_database(db_session: AsyncSession) -> None:
    env = await make_env(db_session)
    wallet = await env.wallets.add(
        env.rub_wallet.model_copy(update={"id": uuid4(), "auto_topup_category_id": env.income.id})
    )
    expense = await env.service.create_transaction(
        env.workspace.id,
        wallet_id=wallet.id,
        category_id=env.expense.id,
        amount=Decimal("3"),
        auto_topup_amount=Decimal("36"),
        occurred_at=datetime(2026, 1, 1),
    )
    saved = await env.service.get_transaction(expense.id, env.workspace.id)
    assert saved.workspace_amount == Decimal("36")
    linked = (await env.transactions.list_linked_topups(env.workspace.id, [expense.id]))[expense.id]
    assert linked.linked_expense_id == expense.id
    assert set((item.currency_id, item.amount) for item in linked.legs) == {
        (env.cny.id, Decimal("36")),
        (env.rub.id, Decimal("3")),
    }
    legs = await env.transactions.list_legs_for_analytics(
        env.workspace.id, date_from=None, date_to=None, wallet_id=None, category_id=None, currency_id=None, type=None
    )
    assert [item.category_type for item in legs] == [CategoryType.EXPENSE]
    observations = await env.transactions.list_dated_topup_legs(
        env.workspace.id, date_from=None, date_to=None, wallet_ids=[wallet.id]
    )
    assert {item.transaction_id for item in observations} == {linked.id}

    updated = await env.service.update_transaction(
        expense.id,
        env.workspace.id,
        wallet_id=wallet.id,
        category_id=env.expense.id,
        amount=Decimal("4"),
        auto_topup_amount=Decimal("44"),
        occurred_at=datetime(2026, 1, 1),
    )
    assert updated.auto_topup_amount == Decimal("44")
    assert (await env.transactions.list_linked_topups(env.workspace.id, [expense.id]))[expense.id].id == linked.id

    await env.service.delete_transaction(expense.id, env.workspace.id)
    assert await env.transactions.get_by_id(linked.id, env.workspace.id) is None


async def test_auto_topup_second_write_conflict_rolls_back_expense(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = await make_env(db_session)
    wallet = await env.wallets.add(
        env.rub_wallet.model_copy(update={"id": uuid4(), "auto_topup_category_id": env.income.id})
    )
    conflicting_id = uuid4()
    await env.transactions.add(
        Transaction(
            id=conflicting_id,
            workspace_id=env.workspace.id,
            category_id=env.income.id,
            wallet_id=wallet.id,
            legs=(leg(env.rub, "3"), leg(env.cny, "36")),
            occurred_at=datetime(2026, 1, 1),
            created_at=CREATED_AT,
        )
    )

    add = env.transactions.add
    expense_ids: list[UUID] = []

    async def add_with_conflict(transaction: Transaction) -> Transaction:
        if transaction.linked_expense_id is not None:
            transaction = transaction.model_copy(update={"id": conflicting_id})
        else:
            expense_ids.append(transaction.id)
        return await add(transaction)

    monkeypatch.setattr(env.transactions, "add", add_with_conflict)
    with pytest.raises(IntegrityError):
        async with db_session.begin_nested():
            await env.service.create_transaction(
                env.workspace.id,
                wallet_id=wallet.id,
                category_id=env.expense.id,
                amount=Decimal("3"),
                auto_topup_amount=Decimal("36"),
                occurred_at=datetime(2026, 1, 1),
            )

    (expense_id,) = expense_ids
    assert await env.transactions.get_by_id(expense_id, env.workspace.id) is None


async def test_concurrent_updates_keep_one_matching_auto_topup(engine: AsyncEngine) -> None:
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    async with sessions.begin() as session:
        env = Environment(session)
        await env.setup()
        wallet = await env.wallets.add(
            env.rub_wallet.model_copy(update={"id": uuid4(), "auto_topup_category_id": env.income.id})
        )
        expense = await create_expense(env, wallet, "3")

    async def replace(amount: str, topup_amount: str) -> Transaction:
        async with sessions.begin() as session:
            repository = Environment(session)
            return await repository.service.update_transaction(
                expense.id,
                env.workspace.id,
                wallet_id=wallet.id,
                category_id=env.expense.id,
                amount=Decimal(amount),
                auto_topup_amount=Decimal(topup_amount),
                occurred_at=expense.occurred_at,
            )

    try:
        await asyncio.wait_for(asyncio.gather(replace("4", "44"), replace("5", "55")), timeout=10)
        async with sessions() as session:
            repository = TransactionRepository(session)
            saved_expense = await repository.get_by_id(expense.id, env.workspace.id)
            assert saved_expense is not None
            topups = await repository.list_linked_topups(env.workspace.id, [expense.id])
            assert len(topups) == 1
            quotes = {leg.currency_id: leg.amount for leg in topups[expense.id].legs}
            assert quotes[env.rub.id] == saved_expense.legs[0].amount
            assert quotes[env.cny.id] == saved_expense.legs[0].amount * 11
    finally:
        async with sessions.begin() as session:
            await session.execute(delete(users_table).where(users_table.c.id == env.user.id))
            await session.execute(delete(currencies_table).where(currencies_table.c.id.in_([env.cny.id, env.rub.id])))


async def test_expense_positions_persist_across_reorder_and_batch_operations(db_session: AsyncSession) -> None:
    env = await make_env(db_session)
    yen = Currency(id=uuid4(), code=f"J{uuid4().hex[:8].upper()}", name="JPY", decimal_places=0)
    await CurrencyRepository(db_session).upsert_many([yen])
    wallet = await env.wallet(env.workspace, yen)
    row = ExpensePositionInput(
        name="Чай", quantity=Decimal("0.35"), unit=ExpensePositionUnit.KILOGRAM, amount=Decimal(2)
    )
    expense = await env.service.create_transaction(
        env.workspace.id,
        wallet_id=wallet.id,
        category_id=env.expense.id,
        amount=Decimal(5),
        occurred_at=None,
        positions=[row] * 501,
    )
    another = await env.service.create_transaction(
        env.workspace.id,
        wallet_id=wallet.id,
        category_id=env.expense.id,
        amount=Decimal(5),
        occurred_at=None,
        positions=[row],
    )

    loaded = await env.service.get_transaction(expense.id, env.workspace.id)
    assert loaded.positions == expense.positions
    serialized = TransactionOut.model_validate(loaded).model_dump(mode="json")["positions"]
    assert serialized[0]["amount"] == "2"
    assert serialized[0]["quantity"] == "0.35"
    reversed_rows = [ExpensePositionUpdate.model_validate(row) for row in reversed(serialized)]
    await env.service.update_transaction(
        expense.id,
        env.workspace.id,
        wallet_id=wallet.id,
        category_id=env.expense.id,
        amount=Decimal(5),
        occurred_at=expense.occurred_at,
        positions=reversed_rows,
    )
    await db_session.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
    assert (await env.service.get_transaction(expense.id, env.workspace.id)).positions == loaded.positions[::-1]

    other_workspace = await env.workspace_(env.user)
    positions = ExpensePositionRepository(db_session)
    assert await positions.list_by_transaction_ids(other_workspace.id, [expense.id, another.id]) == {}
    batch = OperationBatchService(
        env.transactions, env.categories, OperationKindService(env.transactions, env.categories), CategoryType.EXPENSE
    )
    category = await env.category(env.workspace, CategoryType.EXPENSE)
    await batch.move(env.workspace.id, [expense.id, another.id], category.id)
    moved = await env.service.get_transaction(expense.id, env.workspace.id)
    assert (moved.category_id, moved.wallet_id) == (category.id, wallet.id)
    assert moved.positions == loaded.positions[::-1]

    await env.service.delete_transaction(expense.id, env.workspace.id)
    await batch.delete(env.workspace.id, [another.id])
    remaining = await db_session.execute(
        select(expense_positions_table.c.id).where(
            expense_positions_table.c.transaction_id.in_([expense.id, another.id])
        )
    )
    assert remaining.all() == []
