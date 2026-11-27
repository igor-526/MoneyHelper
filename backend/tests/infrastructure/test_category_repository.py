import asyncio
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from sqlalchemy import delete, insert, select
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from core.entities import Category, CategoryType, Currency, Transaction, TransactionLeg, User, Wallet, Workspace
from core.exceptions import AlreadyExistsError, ClientError, ConflictError
from core.services.category import CategoryService
from models import categories as categories_table
from models import currencies as currencies_table
from models import users as users_table
from repositories.category import CategoryRepository
from repositories.currency import CurrencyRepository
from repositories.transaction import TransactionRepository
from repositories.user import UserRepository
from repositories.wallet import WalletRepository
from repositories.workspace import WorkspaceRepository
from tests.fakes import FixedClock, SequentialIdGenerator
from tests.infrastructure.factories import make_workspace_currency

pytestmark = pytest.mark.infrastructure

DEFAULT_CREATED_AT = datetime(2026, 1, 1, tzinfo=UTC)
DEFAULT_OCCURRED_AT = datetime(2026, 1, 1)


async def make_user(db_session: AsyncSession) -> User:
    user = User(
        id=uuid4(),
        email=f"{uuid4()}@example.com",
        password_hash="hashed:password",
        token_version=0,
        created_at=DEFAULT_CREATED_AT,
    )
    await UserRepository(db_session).add(user)
    await db_session.flush()
    return user


async def make_workspace(db_session: AsyncSession, owner: User | None = None) -> Workspace:
    owner = owner if owner is not None else await make_user(db_session)
    currency = await make_workspace_currency(db_session)
    workspace = Workspace(
        id=uuid4(), user_id=owner.id, name="Воркспейс", currency_id=currency.id, created_at=DEFAULT_CREATED_AT
    )
    await WorkspaceRepository(db_session).add(workspace)
    await db_session.flush()
    return workspace


def make_category(
    workspace_id: UUID,
    *,
    type: CategoryType = CategoryType.INCOME,
    name: str = "Зарплата",
    icon: str = "wallet",
    created_at: datetime = DEFAULT_CREATED_AT,
    parent_id: UUID | None = None,
) -> Category:
    return Category(
        id=uuid4(),
        workspace_id=workspace_id,
        type=type,
        name=name,
        icon=icon,
        parent_id=parent_id,
        created_at=created_at,
    )


async def test_add_and_get_by_id(db_session: AsyncSession) -> None:
    user = await make_workspace(db_session)
    repo = CategoryRepository(db_session)
    category = make_category(user.id, name="Зарплата")

    added = await repo.add(category)
    await db_session.flush()

    assert added.name == "Зарплата"
    fetched = await repo.get_by_id(category.id, user.id)
    assert fetched is not None
    assert fetched.name == "Зарплата"
    assert fetched.type == CategoryType.INCOME


async def test_get_by_id_unknown_category_returns_none(db_session: AsyncSession) -> None:
    repo = CategoryRepository(db_session)

    assert await repo.get_by_id(uuid4(), uuid4()) is None


async def test_get_by_id_with_foreign_workspace_id_returns_none(db_session: AsyncSession) -> None:
    owner = await make_workspace(db_session)
    other = await make_workspace(db_session)
    repo = CategoryRepository(db_session)
    category = make_category(owner.id)
    await repo.add(category)
    await db_session.flush()

    assert await repo.get_by_id(category.id, other.id) is None


async def test_list_is_sorted_by_created_at_then_id(db_session: AsyncSession) -> None:
    user = await make_workspace(db_session)
    repo = CategoryRepository(db_session)
    same_moment = datetime(2026, 1, 1, tzinfo=UTC)
    later = datetime(2026, 1, 2, tzinfo=UTC)
    first = make_category(user.id, name="A", created_at=later)
    second = make_category(user.id, name="B", created_at=same_moment)
    third = make_category(user.id, name="C", created_at=same_moment)
    for category in (first, second, third):
        await repo.add(category)
    await db_session.flush()

    items = await repo.list(user.id, type=None, limit=20, offset=0)

    same_moment_ids_sorted = sorted([second.id, third.id])
    assert [item.id for item in items] == [*same_moment_ids_sorted, first.id]


async def test_list_and_count_filter_by_type(db_session: AsyncSession) -> None:
    user = await make_workspace(db_session)
    repo = CategoryRepository(db_session)
    await repo.add(make_category(user.id, type=CategoryType.INCOME, name="Зарплата"))
    await repo.add(make_category(user.id, type=CategoryType.EXPENSE, name="Продукты"))
    await db_session.flush()

    income_items = await repo.list(user.id, type=CategoryType.INCOME, limit=20, offset=0)
    all_items = await repo.list(user.id, type=None, limit=20, offset=0)

    assert [item.type for item in income_items] == [CategoryType.INCOME]
    assert len(all_items) == 2
    assert await repo.count(user.id, type=CategoryType.INCOME) == 1
    assert await repo.count(user.id, type=None) == 2


async def test_count_matches_user_categories(db_session: AsyncSession) -> None:
    user_a = await make_workspace(db_session)
    user_b = await make_workspace(db_session)
    repo = CategoryRepository(db_session)
    await repo.add(make_category(user_a.id, name="A1"))
    await repo.add(make_category(user_a.id, name="A2"))
    await repo.add(make_category(user_b.id, name="B1"))
    await db_session.flush()

    assert await repo.count(user_a.id, type=None) == 2
    assert await repo.count(user_b.id, type=None) == 1


async def test_update_replaces_type_name_and_icon(db_session: AsyncSession) -> None:
    user = await make_workspace(db_session)
    repo = CategoryRepository(db_session)
    category = make_category(user.id, type=CategoryType.INCOME, name="Старое")
    await repo.add(category)
    await db_session.flush()

    updated = await repo.update(
        category.id,
        user.id,
        type=CategoryType.EXPENSE,
        name="Новое",
        icon="banknote",
        now=datetime(2026, 2, 1, tzinfo=UTC),
    )
    await db_session.flush()

    assert updated is not None
    assert updated.type == CategoryType.EXPENSE
    assert updated.name == "Новое"
    assert updated.icon == "banknote"
    assert updated.updated_at == datetime(2026, 2, 1, tzinfo=UTC)


async def test_update_unknown_category_returns_none(db_session: AsyncSession) -> None:
    repo = CategoryRepository(db_session)

    result = await repo.update(
        uuid4(), uuid4(), type=CategoryType.INCOME, name="X", icon="wallet", now=datetime(2026, 1, 1, tzinfo=UTC)
    )

    assert result is None


async def test_update_with_foreign_workspace_id_returns_none(db_session: AsyncSession) -> None:
    owner = await make_workspace(db_session)
    other = await make_workspace(db_session)
    repo = CategoryRepository(db_session)
    category = make_category(owner.id, name="Моё")
    await repo.add(category)
    await db_session.flush()

    result = await repo.update(
        category.id,
        other.id,
        type=CategoryType.EXPENSE,
        name="Чужое",
        icon="banknote",
        now=datetime(2026, 2, 1, tzinfo=UTC),
    )

    assert result is None
    unchanged = await repo.get_by_id(category.id, owner.id)
    assert unchanged is not None
    assert unchanged.name == "Моё"


async def test_delete_success(db_session: AsyncSession) -> None:
    user = await make_workspace(db_session)
    repo = CategoryRepository(db_session)
    category = make_category(user.id)
    await repo.add(category)
    await db_session.flush()

    deleted = await repo.delete(category.id, user.id)
    await db_session.flush()

    assert deleted is True
    assert await repo.get_by_id(category.id, user.id) is None


async def test_delete_with_foreign_workspace_id_returns_false(db_session: AsyncSession) -> None:
    owner = await make_workspace(db_session)
    other = await make_workspace(db_session)
    repo = CategoryRepository(db_session)
    category = make_category(owner.id)
    await repo.add(category)
    await db_session.flush()

    deleted = await repo.delete(category.id, other.id)

    assert deleted is False
    assert await repo.get_by_id(category.id, owner.id) is not None


async def test_delete_unknown_category_returns_false(db_session: AsyncSession) -> None:
    repo = CategoryRepository(db_session)

    assert await repo.delete(uuid4(), uuid4()) is False


async def test_add_duplicate_name_within_type_raises_already_exists(db_session: AsyncSession) -> None:
    user = await make_workspace(db_session)
    repo = CategoryRepository(db_session)
    await repo.add(make_category(user.id, type=CategoryType.INCOME, name="Зарплата"))
    await db_session.flush()

    with pytest.raises(AlreadyExistsError):
        await repo.add(make_category(user.id, type=CategoryType.INCOME, name="Зарплата"))


async def test_update_into_taken_name_within_type_raises_already_exists(db_session: AsyncSession) -> None:
    user = await make_workspace(db_session)
    repo = CategoryRepository(db_session)
    await repo.add(make_category(user.id, type=CategoryType.INCOME, name="A"))
    category_b = make_category(user.id, type=CategoryType.INCOME, name="B")
    await repo.add(category_b)
    await db_session.flush()

    with pytest.raises(AlreadyExistsError):
        await repo.update(
            category_b.id,
            user.id,
            type=CategoryType.INCOME,
            name="A",
            icon="wallet",
            now=datetime(2026, 2, 1, tzinfo=UTC),
        )


async def test_same_name_allowed_for_different_type_same_user(db_session: AsyncSession) -> None:
    user = await make_workspace(db_session)
    repo = CategoryRepository(db_session)
    await repo.add(make_category(user.id, type=CategoryType.INCOME, name="Прочее"))
    await db_session.flush()

    added = await repo.add(make_category(user.id, type=CategoryType.EXPENSE, name="Прочее"))

    assert added.name == "Прочее"


async def test_same_name_allowed_for_same_type_different_user(db_session: AsyncSession) -> None:
    user_a = await make_workspace(db_session)
    user_b = await make_workspace(db_session)
    repo = CategoryRepository(db_session)
    await repo.add(make_category(user_a.id, type=CategoryType.INCOME, name="Зарплата"))
    await db_session.flush()

    added = await repo.add(make_category(user_b.id, type=CategoryType.INCOME, name="Зарплата"))

    assert added.name == "Зарплата"


async def test_check_constraint_rejects_invalid_type(db_session: AsyncSession) -> None:
    user = await make_workspace(db_session)

    with pytest.raises((IntegrityError, ProgrammingError)):
        await db_session.execute(
            insert(categories_table).values(
                id=uuid4(),
                workspace_id=user.id,
                type="savings",
                name="Невалидная",
                icon="wallet",
                created_at=DEFAULT_CREATED_AT,
            )
        )


async def test_deleting_user_cascades_to_categories(db_session: AsyncSession) -> None:
    """Удаление пользователя каскадно чистит его воркспейсы (`workspaces.user_id`), а те — категории внутри."""
    user = await make_user(db_session)
    workspace = await make_workspace(db_session, user)
    repo = CategoryRepository(db_session)
    category = make_category(workspace.id)
    await repo.add(category)
    child = make_category(workspace.id, name="Дочерняя", parent_id=category.id)
    await repo.add(child)
    await db_session.flush()

    await db_session.execute(delete(users_table).where(users_table.c.id == user.id))
    await db_session.flush()

    rows = (
        await db_session.execute(select(categories_table).where(categories_table.c.workspace_id == workspace.id))
    ).all()
    assert rows == []


async def test_competing_parent_moves_cannot_commit_a_cycle(engine: AsyncEngine) -> None:
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    async with sessions.begin() as session:
        workspace = await make_workspace(session)
        repo = CategoryRepository(session)
        first = await repo.add(make_category(workspace.id, name="Первая"))
        second = await repo.add(make_category(workspace.id, name="Вторая"))

    async def move(category: Category, target: Category) -> None:
        async with sessions.begin() as session:
            service = CategoryService(CategoryRepository(session), FixedClock(), SequentialIdGenerator())
            await service.update_category(
                category.id,
                workspace.id,
                type=category.type,
                name=category.name,
                icon=category.icon,
                parent_id=target.id,
            )

    try:
        results = await asyncio.wait_for(
            asyncio.gather(move(first, second), move(second, first), return_exceptions=True), timeout=10
        )
        assert sum(result is None for result in results) == 1
        assert sum(isinstance(result, ClientError) for result in results) == 1
        async with sessions() as session:
            first_saved = await CategoryRepository(session).get_by_id(first.id, workspace.id)
            second_saved = await CategoryRepository(session).get_by_id(second.id, workspace.id)
            assert first_saved is not None
            assert second_saved is not None
            assert (first_saved.parent_id, second_saved.parent_id) in {(second.id, None), (None, first.id)}
    finally:
        async with sessions.begin() as session:
            await session.execute(delete(users_table).where(users_table.c.id == workspace.user_id))
            await session.execute(delete(currencies_table).where(currencies_table.c.id == workspace.currency_id))


async def test_auto_topup_category_cannot_be_changed_or_deleted(db_session: AsyncSession) -> None:
    workspace = await make_workspace(db_session)
    wallet_currency = await make_workspace_currency(db_session)
    repo = CategoryRepository(db_session)
    category = await repo.add(make_category(workspace.id))
    await WalletRepository(db_session).add(
        Wallet(
            id=uuid4(),
            workspace_id=workspace.id,
            name="Кошелёк",
            icon="wallet",
            currency_id=wallet_currency.id,
            auto_topup_category_id=category.id,
            created_at=DEFAULT_CREATED_AT,
        )
    )

    with pytest.raises(ConflictError, match="изменить тип категории автопополнения"):
        async with db_session.begin_nested():
            await repo.update(
                category.id,
                workspace.id,
                type=CategoryType.EXPENSE,
                name=category.name,
                icon=category.icon,
                now=DEFAULT_CREATED_AT,
            )

    with pytest.raises(ConflictError, match="удалить категорию автопополнения"):
        async with db_session.begin_nested():
            await repo.delete(category.id, workspace.id)

    assert await repo.get_by_id(category.id, workspace.id) == category


async def test_delete_category_with_transactions_raises_conflict_error(db_session: AsyncSession) -> None:
    user = await make_workspace(db_session)
    category_repo = CategoryRepository(db_session)
    category = await category_repo.add(make_category(user.id))
    currency = Currency(id=uuid4(), code="RUB", name="Российский рубль", decimal_places=2)
    await CurrencyRepository(db_session).upsert_many([currency])
    wallet = await WalletRepository(db_session).add(
        Wallet(
            id=uuid4(),
            workspace_id=user.id,
            name="Кошелёк",
            icon="wallet",
            currency_id=currency.id,
            created_at=DEFAULT_CREATED_AT,
        )
    )
    await TransactionRepository(db_session).add(
        Transaction(
            id=uuid4(),
            workspace_id=user.id,
            wallet_id=wallet.id,
            category_id=category.id,
            legs=(TransactionLeg(currency_id=currency.id, amount=Decimal("10.00")),),
            occurred_at=DEFAULT_OCCURRED_AT,
            created_at=DEFAULT_CREATED_AT,
        )
    )
    await db_session.flush()

    with pytest.raises(ConflictError):
        await category_repo.delete(category.id, user.id)
