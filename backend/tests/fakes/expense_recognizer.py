import re
from decimal import Decimal

from core.protocols.expense_recognizer import RecognitionCategory, RecognitionImage
from core.schemas.expense_preview import (
    RecognitionResult,
    RecognizedPayment,
    RecognizedPosition,
    RecognizedReceipt,
)

_AMOUNT = re.compile(r"(?<![\d.,-])([0-9]{1,16}(?:[.,][0-9]{1,8})?)\s*([A-Z]{3,8})\b", re.IGNORECASE)
_RECEIPT_CURRENCY = re.compile(r"чек\s+(?:в\s+)?([A-Z]{3,8})\b", re.IGNORECASE)


class MockExpenseRecognizer:
    async def recognize(
        self,
        images: tuple[RecognitionImage, ...],
        *,
        categories: tuple[RecognitionCategory, ...],
        prompt: str,
        wallet_currency: str,
        auto_topup_currency: str | None,
    ) -> RecognitionResult:
        match = _RECEIPT_CURRENCY.search(prompt)
        currency = match.group(1).upper() if match else wallet_currency
        quantity = 1 if "один чек" in prompt.lower() else len(images)
        amounts = (Decimal(300_000), Decimal(200_000)) if currency == "VND" else (Decimal(30), Decimal(20))
        descriptions = ("Продукты", "Товары для дома")
        positions = [
            RecognizedPosition(category_id=category.id, amount=amount, description=description)
            for category, amount, description in zip(categories, amounts, descriptions, strict=False)
        ]
        receipts = [
            RecognizedReceipt(
                id=str(number + 1), currency=currency, total=sum(amounts, Decimal(0)), positions=positions
            )
            for number in range(quantity)
        ]
        payments = [
            RecognizedPayment(
                receipt_ids=[receipt.id for receipt in receipts],
                currency=code.upper(),
                amount=Decimal(amount.replace(",", ".")),
            )
            for amount, code in _AMOUNT.findall(prompt)[:6]
            if Decimal(amount.replace(",", ".")) > 0
        ]
        return RecognitionResult(receipts=receipts, payments=payments)
