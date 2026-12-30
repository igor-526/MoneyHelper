import asyncio
import json
from datetime import datetime
from decimal import Decimal
from typing import Any

import httpx
from pydantic import ValidationError

from core.entities import ExpensePreviewJobError, ReceiptQR
from core.exceptions import FiscalReceiptError
from core.schemas import ExtractedPosition, ExtractedReceipt

_URL = "https://proverkacheka.com/api/v1/check/get"
_MAX_BYTES = 2_000_000
_ERRORS = {
    0: ExpensePreviewJobError.QR_REJECTED,
    2: ExpensePreviewJobError.QR_PENDING,
    3: ExpensePreviewJobError.QR_RATE_LIMIT,
    4: ExpensePreviewJobError.QR_PENDING,
    5: ExpensePreviewJobError.QR_REJECTED,
}
_UNITS = {0: "шт", 11: "кг", 41: "л"}


def _kopecks(value: Any) -> Decimal:
    if type(value) is not int or not 0 <= value < 10**18:
        raise ValueError
    return Decimal(value).scaleb(-2)


def _decode(document: Any, qr: ReceiptQR) -> ExtractedReceipt:
    code = document["code"]
    if type(code) is not int:
        raise ValueError
    if code in _ERRORS:
        raise FiscalReceiptError(_ERRORS[code])
    if code != 1:
        raise ValueError
    receipt = document["data"]["json"]
    timestamp = receipt["dateTime"]
    if not isinstance(timestamp, str) or len(timestamp) < 16:
        raise ValueError
    at = datetime.fromisoformat(timestamp)
    comparable = at.replace(microsecond=0) if qr.seconds else at.replace(second=0, microsecond=0)
    if at.tzinfo is not None or comparable != qr.receipt_at:
        raise ValueError
    total = _kopecks(receipt["totalSum"])
    if type(receipt["operationType"]) is not int or receipt["operationType"] != 1 or total != qr.total:
        raise ValueError
    items = receipt["items"]
    if not isinstance(items, list) or not 1 <= len(items) <= 500:
        raise ValueError
    positions = []
    for index, item in enumerate(items, 1):
        name = item["name"]
        quantity = item["quantity"]
        if not isinstance(name, str) or not name.strip() or "\x00" in name or type(quantity) not in (int, Decimal):
            raise ValueError
        unit_code = item.get("itemsQuantityMeasure")
        positions.append(
            ExtractedPosition(
                row_id=str(index),
                name=name,
                quantity=str(quantity),
                fiscal_quantity=quantity,
                fiscal_unit=_UNITS.get(unit_code) if type(unit_code) is int else None,
                amount=_kopecks(item["sum"]),
            )
        )
    if sum(position.amount for position in positions) != total:
        raise ValueError
    return ExtractedReceipt(currency="RUB", occurred_at=at.date(), total=total, positions=positions)


class ProverkachekaClient:
    def __init__(self, token: str, *, timeout: float = 15, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._token = token
        self._timeout = timeout
        self._transport = transport

    async def fetch(self, qr: ReceiptQR) -> ExtractedReceipt:
        try:
            async with (
                asyncio.timeout(self._timeout),
                httpx.AsyncClient(timeout=self._timeout, transport=self._transport) as client,
                client.stream("POST", _URL, json={"qrraw": qr.raw, "token": self._token}) as response,
            ):
                status = response.status_code
                if status == 429:
                    raise FiscalReceiptError(ExpensePreviewJobError.QR_RATE_LIMIT)
                if 400 <= status < 500:
                    raise FiscalReceiptError(ExpensePreviewJobError.QR_REJECTED)
                if not 200 <= status < 300:
                    raise FiscalReceiptError(ExpensePreviewJobError.PROVIDER_ERROR)
                body = bytearray()
                async for chunk in response.aiter_bytes(chunk_size=65536):
                    if len(body) + len(chunk) > _MAX_BYTES:
                        raise ValueError
                    body.extend(chunk)
                return _decode(json.loads(body, parse_float=Decimal), qr)
        except TimeoutError, httpx.TimeoutException:
            raise FiscalReceiptError(ExpensePreviewJobError.TIMEOUT) from None
        except httpx.HTTPError:
            raise FiscalReceiptError(ExpensePreviewJobError.PROVIDER_ERROR) from None
        except ValueError, KeyError, TypeError, ValidationError, ArithmeticError, RecursionError:
            raise FiscalReceiptError(ExpensePreviewJobError.QR_INVALID) from None
