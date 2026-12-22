from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from core.entities import Category, CategoryType, Transaction, TransactionLeg
from core.exceptions import ClientError, ConflictError, NotFoundError
from core.services import OperationBatchService, OperationKindService
from tests.fakes import InMemoryCategoryRepository, InMemoryTransactionRepository

NOW = datetime(2026, 1, 1, tzinfo=UTC)
OCCURRED = datetime(2026, 1, 15, 10, 0)


async def _setup():
    categories = InMemoryCategoryRepository()
    transactions = InMemoryTransactionRepository(categories)
    ws_id = uuid4()
    wallet_id = uuid4()
    currency_id = uuid4()
    expense_cat = await categories.add(
        Category(
            id=uuid4(), workspace_id=ws_id, type=CategoryType.EXPENSE, name="Расход", icon="wallet", created_at=NOW
        )
    )
    income_cat = await categories.add(
        Category(id=uuid4(), workspace_id=ws_id, type=CategoryType.INCOME, name="Доход", icon="wallet", created_at=NOW)
    )
    return categories, transactions, ws_id, wallet_id, currency_id, expense_cat, income_cat


async def test_batch_add_tags_merges_deduplicates_and_syncs_linked_topup() -> None:
    categories, transactions, ws_id, wallet_id, currency_id, expense_cat, income_cat = await _setup()
    batch = OperationBatchService(
        transactions, categories, OperationKindService(transactions, categories), CategoryType.EXPENSE
    )

    exp1 = await transactions.add(
        Transaction(
            id=uuid4(),
            workspace_id=ws_id,
            wallet_id=wallet_id,
            category_id=expense_cat.id,
            legs=(TransactionLeg(currency_id=currency_id, amount=Decimal("10")),),
            occurred_at=OCCURRED,
            tags=("кафе",),
            created_at=NOW,
        )
    )
    linked_topup = await transactions.add(
        Transaction(
            id=uuid4(),
            workspace_id=ws_id,
            wallet_id=wallet_id,
            category_id=income_cat.id,
            legs=(TransactionLeg(currency_id=currency_id, amount=Decimal("10")),),
            occurred_at=OCCURRED,
            tags=("кафе",),
            linked_expense_id=exp1.id,
            created_at=NOW,
        )
    )
    exp2 = await transactions.add(
        Transaction(
            id=uuid4(),
            workspace_id=ws_id,
            wallet_id=wallet_id,
            category_id=expense_cat.id,
            legs=(TransactionLeg(currency_id=currency_id, amount=Decimal("20")),),
            occurred_at=OCCURRED,
            tags=(),
            created_at=NOW,
        )
    )

    before = datetime.now(UTC)
    await batch.add_tags(ws_id, [exp1.id, exp2.id], [" Кафе ", "Поездка"])

    got1 = await transactions.get_by_id(exp1.id, ws_id)
    got2 = await transactions.get_by_id(exp2.id, ws_id)
    got_topup = await transactions.get_by_id(linked_topup.id, ws_id)
    after = datetime.now(UTC)
    for operation in (got1, got2, got_topup):
        assert operation is not None
        assert operation.tags == ("кафе", "поездка")
        assert operation.updated_at is not None
        assert before <= operation.updated_at <= after
    assert got1.updated_at == got2.updated_at == got_topup.updated_at


async def test_batch_add_tags_exceeding_limit_is_atomic() -> None:
    categories, transactions, ws_id, wallet_id, currency_id, expense_cat, _ = await _setup()
    batch = OperationBatchService(
        transactions, categories, OperationKindService(transactions, categories), CategoryType.EXPENSE
    )

    exp_ok = await transactions.add(
        Transaction(
            id=uuid4(),
            workspace_id=ws_id,
            wallet_id=wallet_id,
            category_id=expense_cat.id,
            legs=(TransactionLeg(currency_id=currency_id, amount=Decimal("10")),),
            occurred_at=OCCURRED,
            tags=("a",),
            created_at=NOW,
        )
    )
    exp_full = await transactions.add(
        Transaction(
            id=uuid4(),
            workspace_id=ws_id,
            wallet_id=wallet_id,
            category_id=expense_cat.id,
            legs=(TransactionLeg(currency_id=currency_id, amount=Decimal("20")),),
            occurred_at=OCCURRED,
            tags=tuple(f"t{i}" for i in range(20)),
            created_at=NOW,
        )
    )

    with pytest.raises(ClientError):
        await batch.add_tags(ws_id, [exp_ok.id, exp_full.id], ["новый"])

    # Ни одна операция в группе не изменилась
    assert (await transactions.get_by_id(exp_ok.id, ws_id)).tags == ("a",)  # type: ignore[union-attr]
    assert len((await transactions.get_by_id(exp_full.id, ws_id)).tags) == 20  # type: ignore[union-attr]


async def test_batch_add_tags_rejects_linked_topup_empty_tags_and_foreign_operations() -> None:
    categories, transactions, ws_id, wallet_id, currency_id, expense_cat, income_cat = await _setup()
    income_batch = OperationBatchService(
        transactions, categories, OperationKindService(transactions, categories), CategoryType.INCOME
    )

    exp = await transactions.add(
        Transaction(
            id=uuid4(),
            workspace_id=ws_id,
            wallet_id=wallet_id,
            category_id=expense_cat.id,
            legs=(TransactionLeg(currency_id=currency_id, amount=Decimal("10")),),
            occurred_at=OCCURRED,
            created_at=NOW,
        )
    )
    linked_topup = await transactions.add(
        Transaction(
            id=uuid4(),
            workspace_id=ws_id,
            wallet_id=wallet_id,
            category_id=income_cat.id,
            legs=(TransactionLeg(currency_id=currency_id, amount=Decimal("10")),),
            occurred_at=OCCURRED,
            linked_expense_id=exp.id,
            created_at=NOW,
        )
    )
    manual_topup = await transactions.add(
        Transaction(
            id=uuid4(),
            workspace_id=ws_id,
            wallet_id=wallet_id,
            category_id=income_cat.id,
            legs=(TransactionLeg(currency_id=currency_id, amount=Decimal("30")),),
            occurred_at=OCCURRED,
            tags=("обмен",),
            created_at=NOW,
        )
    )

    with pytest.raises(ClientError):
        await income_batch.add_tags(ws_id, [manual_topup.id], [])

    with pytest.raises(ConflictError):
        await income_batch.add_tags(ws_id, [manual_topup.id, linked_topup.id], ["новый"])

    with pytest.raises(NotFoundError):
        await income_batch.add_tags(ws_id, [manual_topup.id, exp.id], ["новый"])

    with pytest.raises(NotFoundError):
        await income_batch.add_tags(ws_id, [uuid4()], ["новый"])

    assert (await transactions.get_by_id(manual_topup.id, ws_id)).tags == ("обмен",)  # type: ignore[union-attr]
