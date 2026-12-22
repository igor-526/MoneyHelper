from datetime import date
from typing import Protocol
from uuid import UUID

from core.schemas import LegRecord


class AnalyticsDimensionProtocol(Protocol):
    def key(self, record: LegRecord) -> UUID | date: ...
