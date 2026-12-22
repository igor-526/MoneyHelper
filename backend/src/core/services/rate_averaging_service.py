from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from core.protocols.repositories import TopupLegsForRatesReaderProtocol


class RateAveragingService:
    def __init__(self, transactions: TopupLegsForRatesReaderProtocol) -> None:
        self._transactions = transactions

    async def average_rates(
        self,
        workspace_id: UUID,
        target_id: UUID,
        source_ids: set[UUID],
        *,
        wallet_id: UUID | None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        include_excluded: bool = True,
    ) -> dict[UUID, Decimal]:
        topup_legs = await self._transactions.list_topup_legs_for_rates(
            workspace_id,
            wallet_id=wallet_id,
            date_from=date_from,
            date_to=date_to,
            include_excluded=include_excluded,
        )
        legs_by_transaction: dict[UUID, dict[UUID, Decimal]] = defaultdict(dict)
        for leg in topup_legs:
            legs_by_transaction[leg.transaction_id][leg.currency_id] = leg.amount
        samples: dict[UUID, list[Decimal]] = defaultdict(list)
        for legs_map in legs_by_transaction.values():
            if target_id not in legs_map:
                continue
            for source_id in source_ids:
                if source_id in legs_map:
                    samples[source_id].append(legs_map[target_id] / legs_map[source_id])
        return {source_id: sum(values, Decimal("0")) / len(values) for source_id, values in samples.items()}
