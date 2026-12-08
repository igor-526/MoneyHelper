from decimal import Decimal
from uuid import uuid4

import pytest

from core.entities import Currency
from core.exceptions import ExpensePreviewUnavailableError
from core.protocols.expense_recognizer import RecognitionCategory
from core.schemas.expense_preview import (
    ReceiptClarification,
    RecognitionResult,
    RecognizedPayment,
    RecognizedPosition,
    RecognizedReceipt,
)
from core.services.expense_preview import ExpensePreviewContext, allocate, build_expense_preview


@pytest.fixture
def context() -> ExpensePreviewContext:
    return ExpensePreviewContext(
        Currency(id=uuid4(), code="USDT", name="USDT", decimal_places=2),
        Currency(id=uuid4(), code="RUB", name="RUB", decimal_places=2),
        (RecognitionCategory(uuid4(), "Продукты"), RecognitionCategory(uuid4(), "Другие")),
    )


def _receipt(context: ExpensePreviewContext, receipt_id: str = "1") -> RecognizedReceipt:
    return RecognizedReceipt(
        id=receipt_id,
        currency="VND",
        total=Decimal("500000"),
        positions=[
            RecognizedPosition(category_id=context.categories[0].id, amount=Decimal("300000"), description="Молоко"),
            RecognizedPosition(category_id=context.categories[1].id, amount=Decimal("200000"), description="Мыло"),
        ],
    )


def _payment(currency: str, amount: str, receipt_ids: tuple[str, ...] = ("1",)) -> RecognizedPayment:
    return RecognizedPayment(receipt_ids=list(receipt_ids), currency=currency, amount=Decimal(amount))


def test_foreign_receipt_and_autotopup_are_allocated_independently(context: ExpensePreviewContext) -> None:
    result = RecognitionResult(
        receipts=[_receipt(context)],
        payments=[_payment("USDT", "20"), _payment("RUB", "1800")],
    )
    preview = build_expense_preview(result, context, [], allow_topup=True)
    assert preview.total == Decimal(20)
    assert [item.amount for item in preview.items] == [Decimal(12), Decimal(8)]
    assert [item.auto_topup_amount for item in preview.items] == [Decimal(1080), Decimal(720)]
    assert [item.comment for item in preview.items] == ["Молоко", "Мыло"]
    assert not preview.warnings

    without_prompt = build_expense_preview(result, context, [], allow_topup=False)
    assert all(item.auto_topup_amount is None for item in without_prompt.items)


def test_categories_are_grouped_across_receipts(context: ExpensePreviewContext) -> None:
    result = RecognitionResult(
        receipts=[_receipt(context), _receipt(context, "2")],
        payments=[_payment("USDT", "20.01", ("1", "2"))],
    )
    preview = build_expense_preview(result, context, [], allow_topup=True)
    assert len(preview.items) == 2
    assert len(preview.receipts) == 2
    assert [receipt.wallet_amount for receipt in preview.receipts] == [Decimal("10.01"), Decimal(10)]
    assert [item.amount for item in preview.items] == [Decimal("12.01"), Decimal(8)]


def test_mismatched_total_and_missing_payment_can_be_clarified(context: ExpensePreviewContext) -> None:
    receipt = _receipt(context).model_copy(update={"total": Decimal(400_000)})
    result = RecognitionResult(receipts=[receipt])
    preview = build_expense_preview(result, context, [], allow_topup=False)
    assert not preview.items
    assert preview.receipts[0].needs_clarification
    request = [ReceiptClarification(receipt_ids=["1"], amount=Decimal(20))]
    clarified = build_expense_preview(result, context, request, allow_topup=False)
    assert not clarified.receipts[0].needs_clarification
    assert [item.amount for item in clarified.items] == [Decimal(12), Decimal(8)]


def test_currency_rounding_preserves_total_with_zero_draft_share(context: ExpensePreviewContext) -> None:
    result = RecognitionResult(
        receipts=[_receipt(context)],
        payments=[_payment("USDT", "0.01"), _payment("RUB", "0.01")],
    )
    preview = build_expense_preview(result, context, [], allow_topup=True)
    assert [item.amount for item in preview.items] == [Decimal("0.01"), Decimal(0)]
    assert [item.auto_topup_amount for item in preview.items] == [Decimal("0.01"), None]
    assert preview.warnings
    assert allocate(Decimal(1), [Decimal(1)] * 3, 2) == [Decimal("0.34"), Decimal("0.33"), Decimal("0.33")]


def test_unknown_provider_category_is_rejected(context: ExpensePreviewContext) -> None:
    receipt = _receipt(context)
    invalid = receipt.positions[0].model_copy(update={"category_id": uuid4()})
    receipt = receipt.model_copy(update={"positions": [invalid, receipt.positions[1]]})
    with pytest.raises(ExpensePreviewUnavailableError):
        build_expense_preview(RecognitionResult(receipts=[receipt]), context, [], allow_topup=False)
