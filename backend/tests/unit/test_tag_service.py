from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

from core.entities import Category, CategoryType, Transaction, TransactionLeg
from core.services.tag import TagService
from tests.fakes import InMemoryCategoryRepository, InMemoryTransactionRepository

NOW = datetime(2026, 1, 1, tzinfo=UTC)
OCCURRED = datetime(2026, 1, 15, 12, 0)


async def test_tag_service_lists_unique_sorted_tags_by_scope_and_type() -> None:
    categories = InMemoryCategoryRepository()
    transactions = InMemoryTransactionRepository(categories)
    service = TagService(transactions)

    ws_id = uuid4()
    other_ws_id = uuid4()
    wallet_id = uuid4()
    currency_id = uuid4()

    expense_cat = await categories.add(
        Category(id=uuid4(), workspace_id=ws_id, type=CategoryType.EXPENSE, name="Еда", icon="wallet", created_at=NOW)
    )
    income_cat = await categories.add(
        Category(id=uuid4(), workspace_id=ws_id, type=CategoryType.INCOME, name="Доход", icon="wallet", created_at=NOW)
    )
    other_cat = await categories.add(
        Category(
            id=uuid4(),
            workspace_id=other_ws_id,
            type=CategoryType.EXPENSE,
            name="Чужое",
            icon="wallet",
            created_at=NOW,
        )
    )

    exp_tx = await transactions.add(
        Transaction(
            id=uuid4(),
            workspace_id=ws_id,
            wallet_id=wallet_id,
            category_id=expense_cat.id,
            legs=(TransactionLeg(currency_id=currency_id, amount=Decimal("100")),),
            occurred_at=OCCURRED,
            tags=("поездка", "кафе"),
            created_at=NOW,
        )
    )
    await transactions.add(
        Transaction(
            id=uuid4(),
            workspace_id=ws_id,
            wallet_id=wallet_id,
            category_id=income_cat.id,
            legs=(TransactionLeg(currency_id=currency_id, amount=Decimal("500")),),
            occurred_at=OCCURRED,
            tags=("зарплата", "поездка"),
            created_at=NOW,
        )
    )
    # Автопополнение относится к income
    await transactions.add(
        Transaction(
            id=uuid4(),
            workspace_id=ws_id,
            wallet_id=wallet_id,
            category_id=income_cat.id,
            legs=(TransactionLeg(currency_id=currency_id, amount=Decimal("100")),),
            occurred_at=OCCURRED,
            tags=("авто",),
            linked_expense_id=exp_tx.id,
            created_at=NOW,
        )
    )
    # Другой воркспейс
    await transactions.add(
        Transaction(
            id=uuid4(),
            workspace_id=other_ws_id,
            wallet_id=uuid4(),
            category_id=other_cat.id,
            legs=(TransactionLeg(currency_id=currency_id, amount=Decimal("50")),),
            occurred_at=OCCURRED,
            tags=("чужой",),
            created_at=NOW,
        )
    )
    # Техническая запись is_rate_only
    rate_only_wallet = uuid4()
    await transactions.add(
        Transaction(
            id=uuid4(),
            workspace_id=ws_id,
            wallet_id=rate_only_wallet,
            category_id=income_cat.id,
            legs=(TransactionLeg(currency_id=currency_id, amount=Decimal("1000")),),
            occurred_at=OCCURRED,
            tags=("скрытый",),
            created_at=NOW,
        )
    )
    await transactions.retain_topups_as_rate_only(ws_id, {rate_only_wallet})

    assert await service.list_tags(ws_id) == ["авто", "зарплата", "кафе", "поездка"]
    assert await service.list_tags(ws_id, type=CategoryType.EXPENSE) == ["кафе", "поездка"]
    assert await service.list_tags(ws_id, type=CategoryType.INCOME) == ["авто", "зарплата", "поездка"]
    assert await service.list_tags(other_ws_id) == ["чужой"]

    # Удаление последнего использования убирает тег из словаря
    await transactions.update(
        exp_tx.id,
        ws_id,
        wallet_id=wallet_id,
        category_id=expense_cat.id,
        legs=exp_tx.legs,
        occurred_at=OCCURRED,
        comment=None,
        tags=("поездка",),
        now=NOW,
    )
    assert await service.list_tags(ws_id) == ["авто", "зарплата", "поездка"]
    assert await service.list_tags(ws_id, type=CategoryType.EXPENSE) == ["поездка"]
