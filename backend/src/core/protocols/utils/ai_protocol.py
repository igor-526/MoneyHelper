from typing import Protocol

from core.schemas import (
    ExtractedPosition,
    PhotoExtraction,
    QRRefinement,
    ReceiptClassification,
    ReceiptCollection,
    RecognitionCategory,
    RecognitionImage,
)


class ReceiptExtractorProtocol(Protocol):
    async def extract(
        self, image: RecognitionImage, *, categories: tuple[RecognitionCategory, ...], comment: str | None = None
    ) -> PhotoExtraction: ...

    async def refine(
        self,
        previous: ReceiptCollection,
        *,
        remark: str,
        categories: tuple[RecognitionCategory, ...],
        comment: str | None = None,
    ) -> ReceiptCollection: ...


class ReceiptClassifierProtocol(Protocol):
    async def classify(
        self,
        positions: list[ExtractedPosition],
        *,
        categories: tuple[RecognitionCategory, ...],
        comment: str | None,
        units_only: bool,
    ) -> ReceiptClassification: ...


class QRRefinerProtocol(Protocol):
    async def refine_qr(
        self,
        previous: ReceiptCollection,
        *,
        remark: str,
        categories: tuple[RecognitionCategory, ...],
        comment: str | None,
    ) -> QRRefinement: ...


class ReceiptLLMProtocol(ReceiptExtractorProtocol, ReceiptClassifierProtocol, QRRefinerProtocol, Protocol):
    """Клиент для всех этапов работы с моделью."""
