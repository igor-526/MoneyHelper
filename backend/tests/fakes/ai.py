from datetime import date
from decimal import Decimal
from typing import Literal

from core.exceptions import ExpensePreviewUnavailableError
from core.schemas import (
    ClassifiedReceiptRow,
    ExtractedPosition,
    ExtractedReceipt,
    PhotoExtraction,
    QRRefinement,
    ReceiptClassification,
    ReceiptCollection,
    RecognitionCategory,
    RecognitionImage,
)

MockReceiptScenario = Literal["vnd", "mixed", "missing_date", "discount", "failure"]


class MockReceiptExtractor:
    def __init__(self, scenario: MockReceiptScenario = "vnd") -> None:
        self._scenario = scenario

    async def extract(
        self, image: RecognitionImage, *, categories: tuple[RecognitionCategory, ...], comment: str | None = None
    ) -> PhotoExtraction:
        if self._scenario == "failure":
            raise ExpensePreviewUnavailableError("Моковый сбой распознавания")
        beverage_amount = Decimal(28500 if self._scenario == "discount" else 30000)
        positions = [
            ExtractedPosition(
                name="Рис с курицей",
                quantity="2",
                amount=Decimal(70000),
                category_id=categories[0].id if categories else None,
            ),
            ExtractedPosition(
                name="Зелёный чай",
                quantity="1",
                amount=beverage_amount,
                category_id=categories[-1].id if categories else None,
            ),
        ]
        receipts = [
            ExtractedReceipt(
                currency="VND",
                occurred_at=None if self._scenario == "missing_date" else date(2026, 12, 4),
                total=Decimal(70000) + beverage_amount,
                positions=positions,
            )
        ]
        if self._scenario == "mixed":
            receipts.append(
                ExtractedReceipt(
                    currency="USDT",
                    occurred_at=date(2026, 12, 5),
                    total=Decimal("3.34"),
                    positions=[
                        ExtractedPosition(
                            name="Grab",
                            quantity="1",
                            amount=Decimal("3.34"),
                            category_id=categories[-1].id if categories else None,
                        )
                    ],
                )
            )
        return PhotoExtraction(receipts=receipts)

    async def refine(
        self,
        previous: ReceiptCollection,
        *,
        remark: str,
        categories: tuple[RecognitionCategory, ...],
        comment: str | None = None,
    ) -> PhotoExtraction:
        if self._scenario == "failure":
            raise ExpensePreviewUnavailableError("Моковый сбой распознавания")
        receipts = [receipt.model_copy(deep=True) for receipt in previous.receipts]
        if categories:
            for position in receipts[0].positions:
                position.category_id = categories[0].id
        return PhotoExtraction(receipts=receipts)

    async def classify(
        self,
        positions: list[ExtractedPosition],
        *,
        categories: tuple[RecognitionCategory, ...],
        comment: str | None,
        units_only: bool,
    ) -> ReceiptClassification:
        return ReceiptClassification(
            rows=[
                ClassifiedReceiptRow(
                    row_id=position.row_id or "",
                    category_id=None
                    if units_only
                    else (
                        categories[-1].id
                        if position.name in {"Зелёный чай", "Grab", categories[-1].path}
                        else categories[0].id
                    ),
                )
                for position in positions
            ]
        )

    async def refine_qr(
        self,
        previous: ReceiptCollection,
        *,
        remark: str,
        categories: tuple[RecognitionCategory, ...],
        comment: str | None,
    ) -> QRRefinement:
        return QRRefinement(rows=[])
