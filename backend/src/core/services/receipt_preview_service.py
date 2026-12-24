from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from uuid import UUID

from core.exceptions import ExpensePreviewUnavailableError
from core.schemas import ExpensePreviewJobInput, ExpensePreviewJobResult, ExtractedReceipt
from core.schemas.api import ExpensePreviewBlock, ExpensePreviewItem


@dataclass
class _CategoryGroup:
    amount: Decimal = Decimal(0)
    positions: list[str] = field(default_factory=list)


@dataclass
class _ReceiptGroup:
    total: Decimal = Decimal(0)
    categories: dict[UUID, _CategoryGroup] = field(default_factory=dict)


class ReceiptPreviewService:
    def build(self, data: ExpensePreviewJobInput, receipts: list[ExtractedReceipt]) -> ExpensePreviewJobResult:
        currency = data.context.currency
        requested_amount = data.request.wallet_amount
        allowed = {category.id for category in data.context.categories}
        groups: dict[tuple[date | None, str], _ReceiptGroup] = {}
        warnings: list[str] = []
        for receipt in receipts:
            group = groups.setdefault((receipt.occurred_at, receipt.currency), _ReceiptGroup())
            group.total += receipt.total
            if sum(position.amount for position in receipt.positions) != receipt.total:
                warnings.append("Сумма позиций одного из чеков отличается от итога. Проверьте распознавание.")
            for position in receipt.positions:
                category = next(iter(allowed)) if len(allowed) == 1 else position.category_id
                if category is None or category not in allowed:
                    raise ExpensePreviewUnavailableError("Распознавание вернуло недопустимую категорию")
                share = group.categories.setdefault(category, _CategoryGroup())
                share.amount += position.amount
                share.positions.append(f"{position.name} — {position.quantity}")

        shares = [share.amount for group in groups.values() for share in group.categories.values()]
        mixed_currencies = len({code for _, code in groups}) > 1
        requested_topup = data.request.auto_topup_amount
        topup_currency = data.context.auto_topup_currency if requested_topup is not None else None
        converted = None
        topups = None
        if requested_amount is not None and not mixed_currencies and sum(shares) > 0:
            amounts_in_wallet_currency = currency.allocate(requested_amount, shares)
            converted = iter(amounts_in_wallet_currency)
            if requested_topup is not None and topup_currency is not None:
                topups = iter(topup_currency.allocate(requested_topup, amounts_in_wallet_currency))
        blocks = []
        unit = Decimal(1).scaleb(-currency.decimal_places)
        for index, ((occurred_at, code), group) in enumerate(groups.items(), start=1):
            needs_wallet_amount = converted is None and (
                mixed_currencies or code != currency.code or requested_amount is not None
            )
            if converted is not None:
                amounts = [next(converted) for _ in group.categories]
            elif needs_wallet_amount:
                amounts = [Decimal(0)] * len(group.categories)
            else:
                amounts = [share.amount for share in group.categories.values()]
            items = [
                ExpensePreviewItem(
                    category_id=category,
                    amount=amount,
                    auto_topup_amount=(next(topups) or None) if topups is not None else None,
                    comment="; ".join(share.positions)[:1000],
                )
                for (category, share), amount in zip(group.categories.items(), amounts, strict=True)
            ]
            if converted is None and any(item.amount % unit for item in items):
                warnings.append("Уточните суммы с учётом точности валюты кошелька.")
            blocks.append(
                ExpensePreviewBlock(
                    id=str(index),
                    occurred_at=occurred_at,
                    currency=code,
                    receipt_total=group.total,
                    items=items,
                    needs_wallet_amount=needs_wallet_amount,
                )
            )
        return ExpensePreviewJobResult(
            wallet_id=data.request.wallet_id,
            wallet_amount=requested_amount,
            currency=currency.code,
            auto_topup_amount=requested_topup,
            auto_topup_currency=topup_currency.code if topup_currency is not None else None,
            auto_topup_category_id=data.context.auto_topup_category_id if requested_topup is not None else None,
            blocks=blocks,
            receipts=receipts,
            warnings=list(dict.fromkeys(warnings)),
        )
