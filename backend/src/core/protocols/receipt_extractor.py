from typing import Protocol

from core.protocols.expense_recognizer import RecognitionCategory, RecognitionImage
from core.schemas.receipt_extraction import PhotoExtraction


class ReceiptExtractor(Protocol):
    async def extract(
        self, image: RecognitionImage, *, categories: tuple[RecognitionCategory, ...]
    ) -> PhotoExtraction: ...
