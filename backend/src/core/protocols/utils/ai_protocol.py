from typing import Protocol

from core.schemas import PhotoExtraction, RecognitionCategory, RecognitionImage


class ReceiptExtractorProtocol(Protocol):
    async def extract(
        self, image: RecognitionImage, *, categories: tuple[RecognitionCategory, ...], comment: str | None = None
    ) -> PhotoExtraction: ...

    async def refine(
        self,
        previous: PhotoExtraction,
        *,
        remark: str,
        categories: tuple[RecognitionCategory, ...],
        comment: str | None = None,
    ) -> PhotoExtraction: ...
