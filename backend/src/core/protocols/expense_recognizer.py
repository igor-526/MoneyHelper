from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from core.schemas.expense_preview import RecognitionResult


@dataclass(frozen=True, slots=True)
class RecognitionImage:
    media_type: str
    data: bytes


@dataclass(frozen=True, slots=True)
class RecognitionCategory:
    id: UUID
    path: str


class ExpenseRecognizer(Protocol):
    async def recognize(
        self,
        images: tuple[RecognitionImage, ...],
        *,
        categories: tuple[RecognitionCategory, ...],
        prompt: str,
        wallet_currency: str,
        auto_topup_currency: str | None,
    ) -> RecognitionResult: ...
