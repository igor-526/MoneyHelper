from collections import defaultdict, deque
from collections.abc import Sequence
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal, localcontext
from uuid import UUID

from core.entities import Currency, DatedTopupLegRecord, Transaction
from core.protocols.repositories.transaction_repository import ExpenseEquivalentReader
from core.schemas.money import MONEY_MAX_DIGITS


def amount_in_currency(operation: Transaction, currency_id: UUID) -> Decimal | None:
    return next((leg.amount for leg in operation.legs if leg.currency_id == currency_id), None)


class ExpenseEquivalent:
    def __init__(self, transactions: ExpenseEquivalentReader) -> None:
        self._transactions = transactions

    async def resolve(
        self, workspace_id: UUID, currency: Currency, expenses: Sequence[Transaction]
    ) -> list[Transaction]:
        linked = await self._transactions.list_linked_topups(workspace_id, [expense.id for expense in expenses])
        results: dict[UUID, Transaction] = {}
        pending: list[Transaction] = []
        for expense in expenses:
            topup = linked.get(expense.id)
            exact_amount = amount_in_currency(topup, currency.id) if topup is not None else None
            original_amount = amount_in_currency(expense, currency.id)
            workspace_amount = exact_amount if exact_amount is not None else original_amount
            if workspace_amount is None:
                pending.append(expense)
            else:
                results[expense.id] = expense.model_copy(
                    update={"workspace_amount": workspace_amount, "auto_topup_amount": exact_amount}
                )

        if pending:
            legs = await self._transactions.list_dated_topup_legs(
                workspace_id,
                date_from=None,
                date_to=max(expense.occurred_at for expense in pending),
                include_excluded=True,
                wallet_ids=list({expense.wallet_id for expense in pending}),
            )
            quantum = Decimal(1).scaleb(-currency.decimal_places)
            with localcontext() as context:
                context.prec = MONEY_MAX_DIGITS * 3
                quotes = self._direct_rates(legs, currency.id)
                totals: dict[tuple[UUID, UUID], Decimal] = defaultdict(Decimal)
                counts: dict[tuple[UUID, UUID], int] = defaultdict(int)
                for expense in sorted(pending, key=lambda item: item.occurred_at):
                    leg = expense.legs[0]
                    key = expense.wallet_id, leg.currency_id
                    queue = quotes.get(key)
                    while queue and queue[0][0] <= expense.occurred_at:
                        _, rate = queue.popleft()
                        totals[key] += rate
                        counts[key] += 1
                    if counts[key]:
                        amount = (leg.amount * totals[key] / counts[key]).quantize(quantum, rounding=ROUND_HALF_UP)
                        results[expense.id] = expense.model_copy(update={"workspace_amount": amount})
        return [results.get(expense.id, expense) for expense in expenses]

    @staticmethod
    def _direct_rates(
        legs: Sequence[DatedTopupLegRecord], quote_currency_id: UUID
    ) -> dict[tuple[UUID, UUID], deque[tuple[datetime, Decimal]]]:
        quote_amounts = {leg.transaction_id: leg.amount for leg in legs if leg.currency_id == quote_currency_id}
        rates: dict[tuple[UUID, UUID], list[tuple[datetime, Decimal]]] = defaultdict(list)
        for leg in legs:
            quote_amount = quote_amounts.get(leg.transaction_id)
            if leg.currency_id != quote_currency_id and quote_amount is not None:
                rates[leg.wallet_id, leg.currency_id].append((leg.occurred_at, quote_amount / leg.amount))
        return {key: deque(sorted(samples)) for key, samples in rates.items()}
