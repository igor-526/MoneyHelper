from datetime import date
from uuid import UUID

from core.protocols.strategies import AnalyticsDimensionProtocol
from core.schemas import LegRecord


class WalletDimension:
    def key(self, record: LegRecord) -> UUID:
        return record.wallet_id


class CategoryDimension:
    def key(self, record: LegRecord) -> UUID:
        return record.category_id


class CurrencyDimension:
    def key(self, record: LegRecord) -> UUID:
        return record.currency_id


class DayDimension:
    def key(self, record: LegRecord) -> date:
        return record.occurred_at.date()


DIMENSIONS: dict[str, AnalyticsDimensionProtocol] = {
    "wallet": WalletDimension(),
    "category": CategoryDimension(),
    "currency": CurrencyDimension(),
    "day": DayDimension(),
}
