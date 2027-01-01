import json
import logging
from datetime import date
from decimal import Decimal
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID, uuid4

import httpx
import pytest
from PIL import Image
from pydantic import ValidationError

from clients.ai import OpenAIReceiptExtractor, OpenAIReceiptOptions
from core.entities import Currency, ExpensePreviewJobError
from core.exceptions import ExpensePreviewUnavailableError, ReceiptRecognitionError, StorageOperationError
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
    ReceiptResponseMetadata,
    RecognitionCategory,
    RecognitionImage,
)
from core.schemas.api import ExpensePreviewConfirmItem, ExpensePreviewJobRequest
from settings import settings
from tests.fakes import InMemoryS3Storage, MockReceiptExtractor
from utils import expense_preview_tasks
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
            assert image.data is not None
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
        with pytest.raises(ReceiptRecognitionError) as exc:
            await recognize_preview(data, extractor, storage)
        assert exc.value.code == "invalid_response"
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


@pytest.fixture
def worker_repository(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    sessions = MagicMock()
    repository = SimpleNamespace(start=AsyncMock(), finish=AsyncMock(), is_running=AsyncMock(return_value=True))
    monkeypatch.setattr(expense_preview_tasks, "SessionFactory", sessions)
    monkeypatch.setattr(expense_preview_tasks, "get_expense_preview_job_repository", lambda _: repository)
    repository.save_extracted = AsyncMock(return_value=True)
    return repository


def _logged_failure(caplog: pytest.LogCaptureFixture, job_id: UUID) -> dict:
    records = [record for record in caplog.records if record.name == expense_preview_tasks.__name__]
    (record,) = records
    assert record.levelno == logging.WARNING
    assert record.exc_info is None
    payload = json.loads(record.getMessage().split(": ", 1)[1])
    assert payload["job_id"] == str(job_id)
    return payload


@pytest.mark.parametrize(
    ("failure", "code", "metadata"),
    [
        ("validation", ExpensePreviewJobError.INVALID_RESPONSE, ("stop", None, 13)),
        ("refusal", ExpensePreviewJobError.INVALID_RESPONSE, ("unknown", "model_refused", 13)),
        ("network", ExpensePreviewJobError.PROVIDER_ERROR, (None, None, None)),
        ("storage", ExpensePreviewJobError.UNAVAILABLE, (None, None, None)),
    ],
)
async def test_worker_reports_only_safe_context_for_second_photo(
    caplog: pytest.LogCaptureFixture,
    worker_repository: SimpleNamespace,
    failure: str,
    code: ExpensePreviewJobError,
    metadata: tuple[str | None, str | None, int | None],
) -> None:
    data, storage = job(Decimal(20), photos=2)
    data.request.comment = "секретный-комментарий"
    worker_repository.start.return_value = data
    source = BytesIO()
    Image.new("RGB", (4, 4)).save(source, format="PNG")
    for key in storage.objects:
        storage.objects[key] = (source.getvalue(), "image/png")
    if failure == "storage":
        del storage.objects[data.files[1].storage_key]
    options = OpenAIReceiptOptions(
        "fixture-secret-token", "https://example.com/v1", "fixture-model", None, 100, 32768, 4096, 1
    )
    receipt = {
        "currency": "RUB",
        "occurred_at": None,
        "total": "20",
        "positions": [{"name": "секретная-позиция", "quantity": "1", "amount": "20"}],
    }
    calls = 0

    def respond(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 2 and failure == "network":
            raise httpx.ConnectError(f"секрет-сети {request.url}?token=секрет-URL", request=request)
        content = receipt if calls == 1 else {**receipt, "total": "секретное-значение"}
        refusal = calls == 2 and failure == "refusal"
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "секрет-завершения" if refusal else "stop",
                        "message": {
                            "content": json.dumps({"receipts": [content]}),
                            "refusal": "секрет-отказа" if refusal else None,
                        },
                    }
                ],
                "usage": {"completion_tokens": 99 if calls == 1 else 13},
            },
        )

    job_id = uuid4()
    await expense_preview_tasks.run_expense_preview(
        job_id, OpenAIReceiptExtractor(options, httpx.MockTransport(respond)), storage
    )
    entry = _logged_failure(caplog, job_id)
    assert (entry["stage"], entry["file_number"], entry["code"]) == ("extract_photo", 2, code)
    assert (entry["finish_reason"], entry["refusal"], entry["completion_tokens"]) == metadata
    if failure == "validation":
        assert entry["validation"] == [["receipts[0].total", "Недопустимое значение"]]
    assert "секрет" not in caplog.text and "Traceback" not in caplog.text
    assert "fixture-secret-token" not in caplog.text
    assert worker_repository.finish.await_args.kwargs["error"] is code
    assert worker_repository.finish.await_args.kwargs["result"] is None
    worker_repository.save_extracted.assert_not_awaited()


@pytest.mark.parametrize("structural", [False, True])
async def test_worker_uses_current_classification_batch_in_diagnostics(
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
    worker_repository: SimpleNamespace,
    structural: bool,
) -> None:
    monkeypatch.setattr(settings, "ai_expense_max_output_tokens", 120)
    data, storage = job(Decimal(20))
    worker_repository.start.return_value = data

    class InvalidClassification(MockReceiptExtractor):
        calls = 0

        async def classify(
            self,
            positions: list[ExtractedPosition],
            *,
            categories: tuple[RecognitionCategory, ...],
            comment: str | None,
            units_only: bool,
        ) -> ReceiptClassification:
            self.calls += 1
            metadata = ReceiptResponseMetadata(finish_reason="stop", completion_tokens=self.calls)
            if self.calls == 2 and structural:
                exc = ValidationError.from_exception_data(
                    "секрет-валидатора",
                    [
                        {
                            "type": "value_error",
                            "loc": ("rows", 0, "секрет-путь"),
                            "input": "секрет-значение",
                            "ctx": {"error": ValueError("секрет-сообщение")},
                        }
                    ],
                )
                raise ReceiptRecognitionError.from_validation(exc, metadata) from exc
            response = await super().classify(positions, categories=categories, comment=comment, units_only=units_only)
            if self.calls == 2:
                response.rows[0].row_id = "секрет-идентификатор"
            return response.with_metadata(metadata)

    job_id = uuid4()
    await expense_preview_tasks.run_expense_preview(job_id, InvalidClassification(), storage)
    entry = _logged_failure(caplog, job_id)
    assert (entry["stage"], entry["file_number"], entry["code"]) == ("classify", None, "invalid_response")
    assert entry["completion_tokens"] == 2
    assert entry["validation"][0][0] == ("rows[0].?" if structural else "rows[].row_id")
    assert "секрет" not in caplog.text and "Traceback" not in caplog.text
    assert worker_repository.finish.await_args.kwargs["error"] is ExpensePreviewJobError.INVALID_RESPONSE
    failure = worker_repository.finish.await_args.kwargs["failure"]
    assert failure is not None
    assert failure.metadata.stage == "classify"
    assert failure.metadata.check == ("schema" if structural else "row_id")


def test_truncate_raw_response_keeps_utf8_boundary() -> None:
    payload = "я" * 9000
    truncated = expense_preview_tasks.truncate_raw_response(payload)
    encoded = truncated.encode("utf-8")
    assert len(encoded) <= expense_preview_tasks.RAW_RESPONSE_LIMIT
    assert truncated == "я" * (expense_preview_tasks.RAW_RESPONSE_LIMIT // 2)
    assert expense_preview_tasks.truncate_raw_response("коротко") == "коротко"


async def test_worker_success_does_not_store_failure(
    worker_repository: SimpleNamespace,
) -> None:
    data, storage = job(Decimal(20), categories=(FOOD,))
    worker_repository.start.return_value = data
    await expense_preview_tasks.run_expense_preview(uuid4(), MockReceiptExtractor(), storage)
    assert worker_repository.finish.await_args.kwargs["error"] is None
    assert worker_repository.finish.await_args.kwargs["failure"] is None
    assert worker_repository.finish.await_args.kwargs["result"] is not None


async def test_worker_records_extract_failure_without_model_response(
    caplog: pytest.LogCaptureFixture, worker_repository: SimpleNamespace
) -> None:
    data, storage = job(Decimal(20))
    worker_repository.start.return_value = data
    job_id = uuid4()
    await expense_preview_tasks.run_expense_preview(job_id, MockReceiptExtractor("failure"), storage)
    failure = worker_repository.finish.await_args.kwargs["failure"]
    assert failure is not None
    assert failure.raw_response == ""
    assert failure.metadata.stage == "extract_photo"
    entry = _logged_failure(caplog, job_id)
    assert "raw_response" not in entry
    assert "Рис с курицей" not in caplog.text


async def test_worker_refine_and_truncated_raw_are_stored(
    caplog: pytest.LogCaptureFixture, worker_repository: SimpleNamespace
) -> None:
    data, storage = job(Decimal(20), categories=(FOOD,))
    first = await recognize_preview(data, MockReceiptExtractor(), storage)
    assert first is not None
    worker_repository.start.return_value = data.model_copy(
        update={"previous": PhotoExtraction(receipts=first.receipts), "refine_comment": "Исправь"}
    )

    class FailingRefine(MockReceiptExtractor):
        async def refine(self, *args: object, **kwargs: object) -> PhotoExtraction:
            raise ReceiptRecognitionError(
                ExpensePreviewJobError.INVALID_RESPONSE,
                "Сбой доработки",
                raw_response="я" * 9000 + "секретная-позиция 20.00",
            )

    job_id = uuid4()
    await expense_preview_tasks.run_expense_preview(job_id, FailingRefine(), storage)
    failure = worker_repository.finish.await_args.kwargs["failure"]
    assert failure is not None
    assert failure.metadata.stage == "refine"
    assert len(failure.raw_response.encode("utf-8")) <= expense_preview_tasks.RAW_RESPONSE_LIMIT
    assert "секретная-позиция" not in caplog.text
    assert "20.00" not in json.dumps(_logged_failure(caplog, job_id), ensure_ascii=False)


async def test_worker_warns_when_diagnostics_write_fails(
    caplog: pytest.LogCaptureFixture, worker_repository: SimpleNamespace
) -> None:
    data, storage = job(Decimal(20))
    worker_repository.start.return_value = data
    worker_repository.finish = AsyncMock(return_value=True)
    job_id = uuid4()
    await expense_preview_tasks.run_expense_preview(job_id, MockReceiptExtractor("failure"), storage)
    messages = [record.getMessage() for record in caplog.records if record.name == expense_preview_tasks.__name__]
    assert any(message.startswith("Сбой распознавания:") for message in messages)
    assert f"Не удалось сохранить диагностику сбоя: job_id={job_id}" in messages
    assert worker_repository.finish.await_args.kwargs["error"] is ExpensePreviewJobError.UNAVAILABLE
    assert worker_repository.finish.await_args.kwargs["result"] is None


async def test_schema_classification_failure_is_visible(
    caplog: pytest.LogCaptureFixture, worker_repository: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    data, storage = job(Decimal(20))
    worker_repository.start.return_value = data

    class BrokenSchema(MockReceiptExtractor):
        async def classify(self, positions, *, categories, comment, units_only):
            raise ReceiptRecognitionError.from_validation(
                ValidationError.from_exception_data(
                    "rows",
                    [{"type": "missing", "loc": ("rows",), "input": {}}],
                )
            )

    job_id = uuid4()
    await expense_preview_tasks.run_expense_preview(job_id, BrokenSchema(), storage)
    failure = worker_repository.finish.await_args.kwargs["failure"]
    assert failure.metadata.stage == "classify"
    assert failure.metadata.check == "schema"
    assert "Рис" not in caplog.text


async def test_url_mode_failure_log_hides_presigned_signature(
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
    worker_repository: SimpleNamespace,
) -> None:
    monkeypatch.setattr(settings, "ai_expense_image_mode", "url")
    data, storage = job(Decimal(20))
    worker_repository.start.return_value = data
    signature = "super-secret-signature"
    original = storage.presigned_get_url

    async def signed(key: str) -> str:
        url = await original(key)
        return url.replace(url.split("X-Amz-Signature=")[1], signature)

    storage.presigned_get_url = signed  # type: ignore[method-assign]
    job_id = uuid4()
    with caplog.at_level(logging.WARNING):
        await expense_preview_tasks.run_expense_preview(job_id, MockReceiptExtractor("failure"), storage)
    assert storage.get_calls == []
    assert storage.presign_calls == ["ws/photo_0.png"]
    assert signature not in caplog.text
    assert "X-Amz-Signature" not in caplog.text
    failure = worker_repository.finish.await_args.kwargs["failure"]
    dumped = failure.model_dump_json()
    assert signature not in dumped
    assert "X-Amz-Signature" not in dumped
    assert "https://s3.example" not in dumped
