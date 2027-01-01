from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from core.entities import Currency, ExpensePreviewJobError
from core.exceptions import ReceiptRecognitionError
from core.schemas import (
    ClassifiedReceiptRow,
    ExpensePreviewContext,
    ExpensePreviewFailureTrace,
    ExpensePreviewJobFile,
    ExpensePreviewJobInput,
    ExtractedPosition,
    ExtractedReceipt,
    ReceiptClassification,
    RecognitionCategory,
)
from core.schemas.api import ExpensePreviewJobRequest
from core.services import ReceiptPreviewService, ReceiptRecognitionService
from tests.fakes import FakeS3PresignedGetUrl, InMemoryS3Storage, MockReceiptExtractor

FOOD = RecognitionCategory(id=UUID(int=1), path="Еда")
DRINK = RecognitionCategory(id=UUID(int=2), path="Напитки")


class _Fiscal:
    async def fetch(self, qr: object) -> ExtractedReceipt:
        raise AssertionError("Фискальный этап в этих тестах не нужен")


def _job() -> tuple[ExpensePreviewJobInput, InMemoryS3Storage]:
    storage = InMemoryS3Storage()
    storage.objects["ws/photo.png"] = (b"\0", "image/png")
    data = ExpensePreviewJobInput(
        request=ExpensePreviewJobRequest(
            wallet_id=UUID(int=3), wallet_amount=Decimal(20), category_ids=[FOOD.id, DRINK.id]
        ),
        context=ExpensePreviewContext(
            currency=Currency(id=UUID(int=4), name="Tether", code="USDT", decimal_places=2),
            auto_topup_currency=None,
            categories=(FOOD, DRINK),
        ),
        files=(
            ExpensePreviewJobFile(
                file_id=UUID(int=5),
                storage_key="ws/photo.png",
                content_type="image/png",
                size_bytes=1,
                image_width=4,
                image_height=4,
            ),
        ),
    )
    return data, storage


def _service(extractor: MockReceiptExtractor, image_mode: str = "inline") -> ReceiptRecognitionService:
    return ReceiptRecognitionService(extractor, _Fiscal(), ReceiptPreviewService(), 20, 5, image_mode)


@pytest.mark.parametrize(
    ("invalid", "check"),
    [("missing", "row_id"), ("duplicate", "row_id"), ("category", "category")],
)
async def test_classification_checks_are_distinguishable(invalid: str, check: str) -> None:
    data, storage = _job()
    extractor = MockReceiptExtractor()

    async def classify(positions, *, categories, comment, units_only):
        rows = [ClassifiedReceiptRow(row_id=position.row_id or "", category_id=FOOD.id) for position in positions]
        if invalid == "missing":
            rows.pop()
        elif invalid == "duplicate":
            rows[-1] = rows[0]
        else:
            rows[-1].category_id = uuid4()
        return ReceiptClassification(rows=rows)

    extractor.classify = classify  # type: ignore[method-assign]
    diagnostics = ExpensePreviewFailureTrace()
    with pytest.raises(ReceiptRecognitionError) as exc:
        await _service(extractor).process(data, lambda: storage, diagnostics=diagnostics)
    assert exc.value.code is ExpensePreviewJobError.INVALID_RESPONSE
    snapshot = _service(extractor).failure_metadata(diagnostics)
    assert snapshot.stage == "classify"
    assert snapshot.check == check
    assert snapshot.expected_row_count == 2
    if check == "row_id":
        assert snapshot.received_row_count == (1 if invalid == "missing" else 2)
        assert snapshot.missing_row_count == (1 if invalid in {"missing", "duplicate"} else 0)
        assert snapshot.duplicate_row_count == (1 if invalid == "duplicate" else 0)
    else:
        assert snapshot.invalid_category_count == 1
        assert snapshot.invalid_category_ids
    dumped = snapshot.model_dump_json()
    assert "Рис с курицей" not in dumped
    assert "70000" not in dumped


async def test_qr_classification_failure_keeps_stage_and_check() -> None:
    data, storage = _job()
    data.qrraw = "t=20261207T1200&s=20.00&fn=1234567890123456&i=1&fp=2&n=1"
    data.files = ()
    data.extracted = [
        ExtractedReceipt(
            currency="RUB",
            occurred_at=date(2026, 12, 7),
            total=Decimal(20),
            positions=[
                ExtractedPosition(row_id="1", name="Секретный чай", quantity="1", amount=Decimal(20), fiscal_unit="шт")
            ],
        )
    ]
    extractor = MockReceiptExtractor()

    async def classify(positions, *, categories, comment, units_only):
        return ReceiptClassification(rows=[])

    extractor.classify = classify  # type: ignore[method-assign]
    diagnostics = ExpensePreviewFailureTrace()
    with pytest.raises(ReceiptRecognitionError):
        await _service(extractor).process(data, lambda: storage, diagnostics=diagnostics)
    snapshot = _service(extractor).failure_metadata(diagnostics)
    assert snapshot.stage == "classify"
    assert snapshot.check == "row_id"
    assert "Секретный чай" not in snapshot.model_dump_json()
    assert "qrraw" not in snapshot.model_dump_json()


async def test_url_mode_does_not_download_and_issues_new_link_on_retry() -> None:
    data, storage = _job()
    presigner = FakeS3PresignedGetUrl()
    urls: list[str] = []

    class RecordingExtractor(MockReceiptExtractor):
        async def extract(self, image, *, categories, comment=None):
            assert image.data is None
            assert image.url is not None
            urls.append(image.url)
            return await super().extract(image, categories=categories, comment=comment)

    service = _service(RecordingExtractor(), "url")
    first = await service.process(data, lambda: storage, presigner=lambda: presigner)
    second = await service.process(data, lambda: storage, presigner=lambda: presigner)
    assert first is not None and second is not None
    assert storage.get_calls == []
    assert presigner.calls == ["ws/photo.png", "ws/photo.png"]
    assert urls[0] != urls[1]
    assert "X-Amz-Signature" in urls[0]


async def test_inline_mode_downloads_file() -> None:
    data, storage = _job()
    result = await _service(MockReceiptExtractor()).process(data, lambda: storage)
    assert result is not None
    assert storage.get_calls == ["ws/photo.png"]
