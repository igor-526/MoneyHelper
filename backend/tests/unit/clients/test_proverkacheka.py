import json
from decimal import Decimal

import httpx
import pytest

from clients.proverkacheka import ProverkachekaClient
from core.entities import ExpensePreviewJobError, ReceiptQR
from core.exceptions import ClientError, FiscalReceiptError
from core.services import ExpensePreviewSubmissionService

QR = "t=20261207T1234&s=50.00&fn=1234567890123456&i=001&fp=02&n=1"


def test_validate_normalizes_receipt() -> None:
    raw = "  " + "&".join(reversed(QR.replace("50.00", "050").split("&"))) + "\n"
    assert ReceiptQR.parse(raw).raw == raw.strip()
    assert ExpensePreviewSubmissionService.validate_qr(raw).model_dump(mode="json") == {
        "receipt_at": "2026-12-07T12:34:00",
        "receipt_total": "50.00",
        "currency": "RUB",
        "fn": "1234567890123456",
        "i": "001",
        "fp": "02",
        "n": 1,
    }


@pytest.mark.parametrize(
    "raw",
    [
        "https://example.org/?" + QR,
        QR.replace("&n=1", ""),
        QR.replace("&n=1", "&n=0&n=1"),
        QR.replace("n=1", "n=2"),
        QR.replace("20261207", "20260230"),
        QR.replace("50.00", "0"),
        QR.replace("50.00", "1.001"),
        QR.replace("50.00", "10000000000000000"),
        QR.replace("i=001", "i=000"),
        QR.replace("fp=02", "fp=１２"),
        QR.replace("1234567890123456", "123"),
    ],
)
def test_validate_rejects_invalid_receipt(raw: str) -> None:
    with pytest.raises(ClientError):
        ReceiptQR.parse(raw)


@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (200, 0, "qr_rejected"),
        (200, 2, "qr_pending"),
        (200, 3, "qr_rate_limit"),
        (200, 4, "qr_pending"),
        (200, 5, "qr_rejected"),
        (200, True, "qr_invalid"),
        (200, 8, "qr_invalid"),
        (400, 1, "qr_rejected"),
        (429, 1, "qr_rate_limit"),
        (503, 1, "provider_error"),
    ],
)
async def test_provider_errors_are_safe(status: int, code: int, expected: str) -> None:
    transport = httpx.MockTransport(lambda _: httpx.Response(status, json={"code": code, "data": QR}))
    with pytest.raises(FiscalReceiptError) as info:
        await ProverkachekaClient("fixture-token", transport=transport).fetch(ReceiptQR.parse(QR))
    assert info.value.code == expected
    assert QR not in str(info.value)
    assert "fixture-token" not in str(info.value)


async def test_provider_timeout() -> None:
    def send(request: httpx.Request) -> httpx.Response:
        assert request.extensions["timeout"]["read"] == 0.5
        raise httpx.ReadTimeout(QR)

    with pytest.raises(FiscalReceiptError) as info:
        await ProverkachekaClient("fixture-token", timeout=0.5, transport=httpx.MockTransport(send)).fetch(
            ReceiptQR.parse(QR)
        )
    assert info.value.code is ExpensePreviewJobError.TIMEOUT
    assert QR not in str(info.value)


def _receipt() -> dict:
    return {
        "dateTime": "2026-12-07T12:34:47",
        "operationType": 1,
        "totalSum": 5000,
        "items": [
            {"name": "Напиток", "quantity": 1.25, "sum": 1000, "itemsQuantityMeasure": 41},
            {"name": "Чай", "quantity": 0.125, "sum": 1000, "itemsQuantityMeasure": 11},
            {"name": "Товар", "quantity": 0.5, "sum": 1000, "itemsQuantityMeasure": 0},
            {"name": "Услуга", "quantity": 2, "sum": 1000, "itemsQuantityMeasure": 99},
            {"name": "Упаковка", "quantity": 1, "sum": 1000},
        ],
    }


async def test_transport_and_fiscal_quantity_mapping() -> None:
    def send(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert str(request.url) == "https://proverkacheka.com/api/v1/check/get"
        assert json.loads(request.content) == {"qrraw": QR, "token": "fixture-token"}
        return httpx.Response(200, json={"code": 1, "data": {"json": _receipt()}})

    receipt = await ProverkachekaClient("fixture-token", transport=httpx.MockTransport(send)).fetch(
        ReceiptQR.parse(QR)
    )
    assert (receipt.total, receipt.currency) == (Decimal("50.00"), "RUB")
    assert [row.fiscal_unit for row in receipt.positions] == ["л", "кг", "шт", None, None]
    assert receipt.positions[2].fiscal_quantity == Decimal("0.5")
    assert [row.row_id for row in receipt.positions] == ["1", "2", "3", "4", "5"]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("dateTime", "2026-12-07T12:35:00"),
        ("dateTime", "2026-12-07T12:34:00+03:00"),
        ("operationType", 2),
        ("totalSum", 5001),
        ("items", [{"name": "Чай", "quantity": 1, "sum": 4000}]),
        ("items", [{"name": "Чай", "quantity": 0, "sum": 5000}]),
        ("items", [{"name": " ", "quantity": 1, "sum": 5000}]),
        ("items", [{"name": "Чай", "quantity": 1, "sum": -5000}]),
    ],
)
async def test_mismatched_fiscal_document(field: str, value: object) -> None:
    receipt = {**_receipt(), field: value}
    transport = httpx.MockTransport(lambda _: httpx.Response(200, json={"code": 1, "data": {"json": receipt}}))
    with pytest.raises(FiscalReceiptError) as info:
        await ProverkachekaClient("fixture-token", transport=transport).fetch(ReceiptQR.parse(QR))
    assert info.value.code is ExpensePreviewJobError.QR_INVALID


async def test_provider_transport_error() -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("секрет фискального провайдера", request=request)

    with pytest.raises(FiscalReceiptError) as exc:
        await ProverkachekaClient("fixture-token", transport=httpx.MockTransport(respond)).fetch(ReceiptQR.parse(QR))
    assert exc.value.code == "provider_error"
    assert "секрет" not in str(exc.value)
