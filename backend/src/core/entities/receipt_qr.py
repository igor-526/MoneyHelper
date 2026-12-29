import re
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from core.exceptions import ClientError


@dataclass(frozen=True)
class ReceiptQR:
    raw: str
    receipt_at: datetime
    seconds: bool
    total: Decimal
    fn: str
    i: str
    fp: str

    @classmethod
    def parse(cls, value: str) -> ReceiptQR:
        raw = value.strip()
        error = ClientError("Некорректный QR российского чека")
        if len(raw) > 1024:
            raise error
        pairs = [part.split("=", 1) for part in raw.split("&")]
        if len(pairs) != 6 or any(len(pair) != 2 for pair in pairs):
            raise error
        fields = dict(pairs)
        if fields.keys() != {"t", "s", "fn", "i", "fp", "n"} or fields["n"] != "1":
            raise error
        t, total, fn, i, fp = (fields[key] for key in ("t", "s", "fn", "i", "fp"))
        if not re.fullmatch(r"[0-9]{8}T[0-9]{4}(?:[0-9]{2})?", t):
            raise error
        if not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,2})?", total) or not re.fullmatch(r"[0-9]{16}", fn):
            raise error
        if any(not re.fullmatch(r"[0-9]{1,10}", number) or int(number) == 0 for number in (i, fp)):
            raise error
        amount = Decimal(total)
        if not 0 < amount < Decimal("1e16"):
            raise error
        seconds = len(t) == 15
        try:
            timestamp = datetime(
                int(t[:4]), int(t[4:6]), int(t[6:8]), int(t[9:11]), int(t[11:13]), int(t[13:]) if seconds else 0
            )
        except ValueError:
            raise error from None
        return cls(raw, timestamp, seconds, amount.quantize(Decimal(".01")), fn, i, fp)
