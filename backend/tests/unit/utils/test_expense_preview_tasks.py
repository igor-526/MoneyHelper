from datetime import date
from decimal import Decimal
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import pytest

from core.entities import Currency
from core.exceptions import ExpensePreviewUnavailableError, StorageOperationError
from core.schemas import (
    ClassifiedReceiptRow,
    ExpensePreviewContext,
    ExpensePreviewJobFile,
    ExpensePreviewJobInput,
    ExtractedPosition,
    ExtractedReceipt,
    PhotoExtraction,
    ReceiptClassification,
    ReceiptCollection,
    RecognitionCategory,
    RecognitionImage,
)
from core.schemas.api import ExpensePreviewConfirmItem, ExpensePreviewJobRequest
from settings import settings
from tests.fakes import InMemoryS3Storage, MockReceiptExtractor
from utils.expense_preview_tasks import recognize_preview

FOOD = RecognitionCategory(id=UUID(int=1), path="Еда")


DRINK = RecognitionCategory(id=UUID(int=2), path="Напитки")


def job(
    amount: Decimal | None, categories: tuple[RecognitionCategory, ...] = (FOOD, DRINK), photos: int = 1
) -> tuple[ExpensePreviewJobInput, InMemoryS3Storage]:
    storage = InMemoryS3Storage()
    job_files: list[ExpensePreviewJobFile] = []
    for index in range(photos):
        key = f"ws/photo_{index}.png"
        storage.objects[key] = (bytes([index]), "image/png")
        job_files.append(
            ExpensePreviewJobFile(file_id=UUID(int=100 + index), storage_key=key, content_type="image/png")
        )
    data = ExpensePreviewJobInput(
        request=ExpensePreviewJobRequest(
            wallet_id=UUID(int=3), wallet_amount=amount, category_ids=[category.id for category in categories]
        ),
        context=ExpensePreviewContext(
            currency=Currency(id=UUID(int=4), name="Tether", code="USDT", decimal_places=2),
            auto_topup_currency=None,
            categories=categories,
        ),
        files=tuple(job_files),
    )
    return data, storage


async def test_each_photo_is_processed_once_and_positions_are_grouped() -> None:
    class RecordingExtractor(MockReceiptExtractor):
        calls: list[bytes]

        def __init__(self) -> None:
            super().__init__("discount")
            self.calls = []

        async def extract(
            self, image: RecognitionImage, *, categories: tuple[RecognitionCategory, ...], comment: str | None = None
        ) -> PhotoExtraction:
            self.calls.append(image.data)
            return await super().extract(image, categories=categories)

    data, storage = job(Decimal("9.12"), photos=3)
    extractor = RecordingExtractor()
    preview = await recognize_preview(data, extractor, storage)
    assert storage.get_calls == ["ws/photo_0.png", "ws/photo_1.png", "ws/photo_2.png"]
    assert extractor.calls == [b"\0", b"\1", b"\2"]
    assert preview is not None
    block = preview.blocks[0]
    assert block.receipt_total == 295500
    assert [item.amount for item in block.items] == [Decimal("6.48"), Decimal("2.64")]
    assert block.items[1].comment is None
    assert [(row.name, row.quantity) for row in block.items[1].positions] == [("Зелёный чай", Decimal(1))] * 3


async def test_one_category_is_assigned_without_classification_and_date_may_be_missing() -> None:
    class AssureNoClassification(MockReceiptExtractor):
        classify = AsyncMock(side_effect=AssertionError("Классификация не нужна"))

        async def extract(
            self, image: RecognitionImage, *, categories: tuple[RecognitionCategory, ...], comment: str | None = None
        ) -> PhotoExtraction:
            assert categories == ()
            return await super().extract(image, categories=categories)

    data, storage = job(Decimal("3.34"), categories=(FOOD,))
    preview = await recognize_preview(data, AssureNoClassification("missing_date"), storage)
    assert preview is not None
    block = preview.blocks[0]
    assert block.occurred_at is None
    assert [item.category_id for item in block.items] == [FOOD.id]
    assert block.items[0].amount == Decimal("3.34")


@pytest.mark.parametrize("invalid", [None, "missing", "duplicate", "category"])
async def test_photo_classification_batches_keep_original_fields_and_order(
    monkeypatch: pytest.MonkeyPatch, invalid: str | None
) -> None:
    monkeypatch.setattr(settings, "ai_expense_max_output_tokens", 480)
    food = FOOD.model_copy(update={"description": "Продукты"})
    data, storage = job(Decimal("13.50"), categories=(food, DRINK), photos=2)
    data.request.comment = "Разнести покупки"
    extractor = MockReceiptExtractor("mixed")
    extract = AsyncMock(wraps=extractor.extract)
    monkeypatch.setattr(extractor, "extract", extract)

    class ScriptedClassification:
        def __init__(self) -> None:
            self.batches: list[list[str | None]] = []

        async def classify(
            self,
            positions: list[ExtractedPosition],
            *,
            categories: tuple[RecognitionCategory, ...],
            comment: str | None,
            units_only: bool,
        ) -> ReceiptClassification:
            assert categories == (food, DRINK)
            assert categories[0].description == "Продукты"
            assert comment == "Разнести покупки"
            assert not units_only
            self.batches.append([position.row_id for position in positions])
            rows = [ClassifiedReceiptRow(row_id=position.row_id or "", category_id=food.id) for position in positions]
            if invalid == "missing":
                rows.pop()
            elif invalid == "duplicate":
                rows[-1] = rows[0]
            elif invalid == "category":
                rows[-1].category_id = uuid4()
            return ReceiptClassification(rows=list(reversed(rows)))

    classifier = ScriptedClassification()
    monkeypatch.setattr(extractor, "classify", classifier.classify)
    if invalid is not None:
        with pytest.raises(ExpensePreviewUnavailableError):
            await recognize_preview(data, extractor, storage)
        return

    result = await recognize_preview(data, extractor, storage)
    assert result is not None
    assert extract.await_count == 2
    assert all(call.kwargs == {"categories": (), "comment": None} for call in extract.await_args_list)
    assert classifier.batches == [["1", "2", "3", "4"], ["5", "6"]]
    assert [(receipt.currency, receipt.occurred_at, receipt.total) for receipt in result.receipts] == [
        ("VND", date(2026, 12, 4), Decimal(100000)),
        ("USDT", date(2026, 12, 5), Decimal("3.34")),
    ] * 2
    expected_positions = [
        ("Рис с курицей", "2", Decimal(70000)),
        ("Зелёный чай", "1", Decimal(30000)),
        ("Grab", "1", Decimal("3.34")),
    ] * 2
    assert [
        (position.row_id, position.name, position.quantity, position.amount, position.category_id)
        for receipt in result.receipts
        for position in receipt.positions
    ] == [
        (str(index), name, quantity, amount, food.id)
        for index, (name, quantity, amount) in enumerate(expected_positions, start=1)
    ]


async def test_mixed_currencies_on_one_photo_need_manual_amounts() -> None:
    data, storage = job(Decimal("10.01"))
    preview = await recognize_preview(data, MockReceiptExtractor("mixed"), storage)
    assert preview is not None
    assert [(block.currency, block.receipt_total) for block in preview.blocks] == [
        ("VND", Decimal(100000)),
        ("USDT", Decimal("3.34")),
    ]
    assert all(block.needs_wallet_amount for block in preview.blocks)


@pytest.mark.parametrize(
    ("known_unit", "suggestion", "expected_unit"),
    [("кг", None, "кг"), (None, None, "шт"), (None, "л", "л"), (None, "бобина", "шт")],
)
async def test_qr_one_category_only_classifies_missing_units(
    monkeypatch: pytest.MonkeyPatch, known_unit: str | None, suggestion: str | None, expected_unit: str
) -> None:
    data, storage = job(Decimal("1.20"), categories=(FOOD,), photos=0)
    unknown = ExtractedPosition(
        row_id="1",
        name="Чай",
        quantity="0.5",
        amount=Decimal(50),
        fiscal_quantity=Decimal("0.5"),
        fiscal_unit=known_unit,
    )
    known = unknown.model_copy(update={"row_id": "2", "fiscal_unit": "кг"})
    data.qrraw = "t=20261207T1200&s=100.00&fn=1234567890123456&i=1&fp=2&n=1"
    data.extracted = [
        ExtractedReceipt(currency="RUB", occurred_at=date(2026, 12, 7), total=Decimal(100), positions=[unknown, known])
    ]
    extractor = MockReceiptExtractor()
    classify = AsyncMock(return_value=ReceiptClassification(rows=[ClassifiedReceiptRow(row_id="1", unit=suggestion)]))
    monkeypatch.setattr(extractor, "classify", classify)

    result = await recognize_preview(data, extractor, storage)
    assert result is not None
    if known_unit is None:
        classify.assert_awaited_once_with([unknown], categories=(FOOD,), comment=None, units_only=True)
    else:
        classify.assert_not_awaited()
    assert not storage.get_calls
    first, second = result.receipts[0].positions
    assert (first.category_id, first.fiscal_unit, first.fiscal_quantity, first.amount) == (
        FOOD.id,
        expected_unit,
        Decimal("0.5"),
        Decimal(50),
    )
    assert second.fiscal_unit == "кг"


async def test_rounding_remainder_is_distributed_across_blocks_and_preserves_total() -> None:
    class TwoReceipts(MockReceiptExtractor):
        async def extract(
            self, image: RecognitionImage, *, categories: tuple[RecognitionCategory, ...], comment: str | None = None
        ) -> PhotoExtraction:
            return PhotoExtraction(
                receipts=[
                    ExtractedReceipt(
                        currency="VND",
                        occurred_at=date(2026, 12, day),
                        total=Decimal(2),
                        positions=[
                            ExtractedPosition(
                                name=category.path, quantity="1", amount=Decimal(1), category_id=category.id
                            )
                            for category in (FOOD, DRINK)
                        ],
                    )
                    for day in (4, 5)
                ]
            )

    data, storage = job(Decimal("0.07"))
    preview = await recognize_preview(data, TwoReceipts(), storage)
    assert preview is not None
    amounts = [item.amount for block in preview.blocks for item in block.items]
    assert amounts == [Decimal("0.02"), Decimal("0.02"), Decimal("0.02"), Decimal("0.01")]


async def test_mock_provider_failure_is_exposed_to_worker() -> None:
    data, storage = job(None)
    with pytest.raises(ExpensePreviewUnavailableError):
        await recognize_preview(data, MockReceiptExtractor("failure"), storage)


async def test_different_wallet_currency_requires_input_without_disclosed_charge() -> None:
    data, storage = job(None)
    preview = await recognize_preview(data, MockReceiptExtractor(), storage)
    assert preview is not None
    assert preview.wallet_amount is None
    assert preview.blocks[0].needs_wallet_amount
    assert [item.amount for item in preview.blocks[0].items] == [0, 0]


async def test_matching_wallet_currency_keeps_source_amounts_and_warns_about_mismatch() -> None:
    class WrongTotal(MockReceiptExtractor):
        async def extract(
            self, image: RecognitionImage, *, categories: tuple[RecognitionCategory, ...], comment: str | None = None
        ) -> PhotoExtraction:
            extraction = await super().extract(image, categories=categories)
            extraction.receipts[0].total += Decimal(1000)
            return extraction

    original, storage = job(None)
    currency = original.context.currency.model_copy(update={"code": "VND", "decimal_places": 0})
    data = original.model_copy(update={"context": original.context.model_copy(update={"currency": currency})})
    preview = await recognize_preview(data, WrongTotal(), storage)
    assert preview is not None
    assert [item.amount for item in preview.blocks[0].items] == [70000, 30000]
    assert not preview.blocks[0].needs_wallet_amount
    assert preview.warnings


def job_with_topup(wallet_amount: str, auto_topup_amount: str) -> tuple[ExpensePreviewJobInput, InMemoryS3Storage]:
    data, storage = job(Decimal(wallet_amount))
    data.request.auto_topup_amount = Decimal(auto_topup_amount)
    category_id = UUID(int=5)
    base_currency = Currency(id=UUID(int=6), name="Рубль", code="RUB", decimal_places=2)
    context = data.context.model_copy(
        update={"auto_topup_currency": base_currency, "auto_topup_category_id": category_id}
    )
    return data.model_copy(update={"context": context}), storage


async def test_base_currency_equivalent_is_allocated_with_its_own_rounding() -> None:
    data, storage = job_with_topup("10", "30.01")
    preview = await recognize_preview(data, MockReceiptExtractor(), storage)
    assert preview is not None
    assert preview.auto_topup_amount == Decimal("30.01")
    assert preview.auto_topup_currency == "RUB"
    assert [item.auto_topup_amount for item in preview.blocks[0].items] == [Decimal("21.01"), Decimal("9")]


async def test_zero_wallet_share_does_not_receive_topup() -> None:
    data, storage = job_with_topup("0.01", "1.23")
    preview = await recognize_preview(data, MockReceiptExtractor(), storage)
    assert preview is not None
    assert [item.amount for item in preview.blocks[0].items] == [Decimal("0.01"), Decimal("0")]
    assert [item.auto_topup_amount for item in preview.blocks[0].items] == [Decimal("1.23"), None]


async def test_mixed_currencies_keep_total_equivalent_for_manual_distribution() -> None:
    data, storage = job_with_topup("10", "30.01")
    preview = await recognize_preview(data, MockReceiptExtractor("mixed"), storage)
    assert preview is not None
    assert preview.auto_topup_amount == Decimal("30.01")
    assert preview.auto_topup_currency == "RUB"
    assert all(item.auto_topup_amount is None for block in preview.blocks for item in block.items)


def test_missing_topup_preserves_serialization_for_existing_idempotency_keys() -> None:
    request = ExpensePreviewJobRequest(wallet_id=UUID(int=3), wallet_amount=Decimal("9.12"))
    item = ExpensePreviewConfirmItem(category_id=FOOD.id, amount=Decimal("9.12"))
    assert request.model_dump_json() == f'{{"wallet_id":"{UUID(int=3)}","category_ids":[],"wallet_amount":"9.12"}}'
    legacy = f'{{"category_id":"{FOOD.id}","amount":"9.12","comment":null}}'
    assert item.model_dump_json() == legacy
    empty = ExpensePreviewConfirmItem(category_id=FOOD.id, amount=Decimal("9.12"), positions=[])
    assert empty.model_dump_json() == legacy


async def test_recognize_preview_propagates_s3_read_error() -> None:
    storage = InMemoryS3Storage(fail_get=True)
    data = ExpensePreviewJobInput(
        request=ExpensePreviewJobRequest(wallet_id=uuid4(), category_ids=[], wallet_amount=Decimal("10")),
        context=ExpensePreviewContext(
            currency=Currency(id=uuid4(), name="USDT", code="USDT", decimal_places=2),
            auto_topup_currency=None,
            categories=(RecognitionCategory(id=uuid4(), path="Еда"),),
        ),
        files=(ExpensePreviewJobFile(file_id=uuid4(), storage_key="ws/missing.png", content_type="image/png"),),
    )
    with pytest.raises(StorageOperationError):
        await recognize_preview(data, MockReceiptExtractor(), storage)


async def test_refine_uses_previous_receipts_without_reading_photos() -> None:
    data, storage = job(None)
    first = await recognize_preview(data, MockReceiptExtractor(), storage)
    assert first is not None
    calls: list[tuple[str, str | None]] = []

    class RefineRecorder(MockReceiptExtractor):
        async def refine(
            self,
            previous: ReceiptCollection,
            *,
            remark: str,
            categories: tuple[RecognitionCategory, ...],
            comment: str | None = None,
        ) -> PhotoExtraction:
            calls.append((remark, comment))
            return await super().refine(previous, remark=remark, categories=categories, comment=comment)

    storage.get_calls.clear()
    refined_data = data.model_copy(
        update={
            "previous": PhotoExtraction(receipts=first.receipts),
            "refine_comment": "Всё в напитки",
            "request": data.request.model_copy(update={"comment": "чай в напитки"}),
        }
    )
    refined = await recognize_preview(refined_data, RefineRecorder(), storage)
    assert refined is not None
    assert storage.get_calls == []
    assert calls == [("Всё в напитки", "чай в напитки")]
    assert {item.category_id for block in refined.blocks for item in block.items} == {FOOD.id}
