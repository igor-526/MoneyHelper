from typing import Protocol

from core.entities import ReceiptQR
from core.schemas import ExtractedReceipt


class FiscalReceiptProtocol(Protocol):
    async def fetch(self, qr: ReceiptQR) -> ExtractedReceipt: ...
