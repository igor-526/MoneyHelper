from decimal import Decimal
from uuid import uuid4

import pytest

from core.entities import Currency
from core.exceptions import ExpensePreviewUnavailableError
from core.schemas import (
    ExpensePreviewContext,
    ExpensePreviewJobInput,
    ExtractedPosition,
    ExtractedReceipt,
    RecognitionCategory,
)
from core.schemas.api import ExpensePreviewJobRequest
from core.services import ReceiptPreviewService


@pytest.fixture
def context() -> ExpensePreviewContext:
    return ExpensePreviewContext(
        currency=Currency(id=uuid4(), code="USDT", name="USDT", decimal_places=2),
        auto_topup_currency=Currency(id=uuid4(), code="RUB", name="RUB", decimal_places=2),
        auto_topup_category_id=uuid4(),
        categories=(RecognitionCategory(id=uuid4(), path="Продукты"), RecognitionCategory(id=uuid4(), path="Другие")),
    )


def _job(
    context: ExpensePreviewContext, amount: str | None = None, topup: str | None = None
) -> ExpensePreviewJobInput:
    return ExpensePreviewJobInput(
        request=ExpensePreviewJobRequest(
            wallet_id=uuid4(),
            wallet_amount=Decimal(amount) if amount else None,
            auto_topup_amount=Decimal(topup) if topup else None,
        ),
        context=context,
        files=(),
    )


@pytest.fixture
def receipt(context: ExpensePreviewContext) -> ExtractedReceipt:
    return ExtractedReceipt(
        currency="VND",
        occurred_at=None,
        total=Decimal(500000),
        positions=[
            ExtractedPosition(
                category_id=context.categories[0].id, amount=Decimal(300000), name="Молоко", quantity="2"
            ),
            ExtractedPosition(category_id=context.categories[1].id, amount=Decimal(200000), name="Мыло", quantity="1"),
        ],
    )


def test_foreign_receipt_and_autotopup_are_allocated(
    context: ExpensePreviewContext, receipt: ExtractedReceipt
) -> None:
    preview = ReceiptPreviewService().build(_job(context, "20", "1800"), [receipt])
    items = preview.blocks[0].items
    assert [item.amount for item in items] == [Decimal(12), Decimal(8)]
    assert [item.auto_topup_amount for item in items] == [Decimal(1080), Decimal(720)]
    assert [item.comment for item in items] == ["Молоко — 2", "Мыло — 1"]
    assert preview.auto_topup_category_id == context.auto_topup_category_id
    assert preview.auto_topup_currency == "RUB"
    assert not preview.warnings


def test_categories_are_grouped_across_receipts(context: ExpensePreviewContext, receipt: ExtractedReceipt) -> None:
    preview = ReceiptPreviewService().build(_job(context, "20.01"), [receipt, receipt])
    (block,) = preview.blocks
    assert block.receipt_total == Decimal(1000000)
    assert [item.amount for item in block.items] == [Decimal("12.01"), Decimal(8)]
    assert all(item.auto_topup_amount is None for item in block.items)
    assert preview.auto_topup_category_id is None


def test_mismatched_total_and_missing_payment_can_be_clarified(
    context: ExpensePreviewContext, receipt: ExtractedReceipt
) -> None:
    receipt = receipt.model_copy(update={"total": Decimal(400000)})
    preview = ReceiptPreviewService().build(_job(context), [receipt])
    assert preview.warnings
    assert preview.blocks[0].needs_wallet_amount
    assert all(item.amount == 0 for item in preview.blocks[0].items)
    clarified = ReceiptPreviewService().build(_job(context, "20"), [receipt])
    assert not clarified.blocks[0].needs_wallet_amount
    assert [item.amount for item in clarified.blocks[0].items] == [Decimal(12), Decimal(8)]


def test_currency_rounding_preserves_total_with_zero_draft_share(
    context: ExpensePreviewContext, receipt: ExtractedReceipt
) -> None:
    preview = ReceiptPreviewService().build(_job(context, "0.01", "0.01"), [receipt])
    items = preview.blocks[0].items
    assert [item.amount for item in items] == [Decimal("0.01"), Decimal(0)]
    assert [item.auto_topup_amount for item in items] == [Decimal("0.01"), None]


def test_unknown_provider_category_is_rejected(context: ExpensePreviewContext, receipt: ExtractedReceipt) -> None:
    invalid = receipt.positions[0].model_copy(update={"category_id": uuid4()})
    receipt = receipt.model_copy(update={"positions": [invalid, receipt.positions[1]]})
    with pytest.raises(ExpensePreviewUnavailableError):
        ReceiptPreviewService().build(_job(context), [receipt])
