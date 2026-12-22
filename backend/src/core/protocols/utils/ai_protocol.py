from typing import Protocol

from core.schemas import PhotoExtraction, RecognitionCategory, RecognitionImage


class ReceiptExtractorProtocol(Protocol):
    async def extract(
        self, image: RecognitionImage, *, categories: tuple[RecognitionCategory, ...]
    ) -> PhotoExtraction: ...
