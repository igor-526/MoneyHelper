from datetime import datetime

import pytest

from core.entities import ReceiptQR
from core.exceptions import ClientError


def _qr(t: str) -> str:
    return f"t={t}&s=50.00&fn=1234567890123456&i=1&fp=2&n=1"


@pytest.mark.parametrize(
    ("t", "expected", "seconds"),
    [
        ("20261207T0000", datetime(2026, 12, 7, 0, 0), False),
        ("20261207T2359", datetime(2026, 12, 7, 23, 59), False),
        ("20261207T235958", datetime(2026, 12, 7, 23, 59, 58), True),
    ],
)
def test_parse_reads_receipt_time(t: str, expected: datetime, seconds: bool) -> None:
    qr = ReceiptQR.parse(_qr(t))
    assert (qr.receipt_at, qr.seconds) == (expected, seconds)


@pytest.mark.parametrize("t", ["20261207T2400", "20261207T240000"])
def test_parse_rejects_hour_24(t: str) -> None:
    with pytest.raises(ClientError, match="Некорректный QR"):
        ReceiptQR.parse(_qr(t))
