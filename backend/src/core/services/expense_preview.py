from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal, localcontext
from uuid import UUID

from core.entities import Currency
from core.exceptions.expense_preview import ExpensePreviewUnavailableError
from core.protocols.expense_recognizer import RecognitionCategory
from core.schemas.expense_preview import (
    ExpensePreviewItem,
    PreviewReceipt,
    ReceiptClarification,
    RecognitionResult,
    RecognizedPayment,
    RecognizedPosition,
    RecognizedReceipt,
)


@dataclass(frozen=True, slots=True)
class ExpensePreviewContext:
    currency: Currency
    auto_topup_currency: Currency | None
    categories: tuple[RecognitionCategory, ...]
    auto_topup_category_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class ExpensePreview:
    items: list[ExpensePreviewItem]
    receipts: list[PreviewReceipt]
    warnings: list[str]
    total: Decimal


@dataclass(slots=True)
class CategoryShare:
    amount: Decimal = Decimal(0)
    topup: Decimal = Decimal(0)
    positions: list[str] = field(default_factory=list)


def allocate(total: Decimal, weights: list[Decimal], places: int) -> list[Decimal]:
    weight_sum = sum(weights)
    with localcontext(prec=100):
        units = int(total.scaleb(places))
        exact = [units * weight / weight_sum for weight in weights]
        shares = [int(share) for share in exact]
        priority = sorted(range(len(weights)), key=lambda index: exact[index] - shares[index], reverse=True)
        for index in priority[: units - sum(shares)]:
            shares[index] += 1
        return [Decimal(share).scaleb(-places) for share in shares]


def _payment_amounts(
    receipts: Mapping[str, RecognizedReceipt],
    payments: Iterable[RecognizedPayment | ReceiptClarification],
    currency: Currency,
    warnings: list[str],
) -> dict[str, Decimal]:
    amounts: dict[str, Decimal] = {}
    payments = list(payments)
    mentions = [receipt_id for payment in payments for receipt_id in payment.receipt_ids]
    for payment in payments:
        identifiers = payment.receipt_ids
        if any(
            receipt_id not in receipts or mentions.count(receipt_id) != 1 for receipt_id in identifiers
        ) or payment.amount != payment.amount.quantize(Decimal(1).scaleb(-currency.decimal_places)):
            warnings.append("Не удалось сопоставить указанное списание с чеками или точностью валюты")
            continue
        group = [receipts[receipt_id] for receipt_id in identifiers]
        if len({receipt.currency for receipt in group}) != 1:
            warnings.append("Для чеков в разных валютах укажите отдельные суммы списания")
            continue
        splits = allocate(payment.amount, [receipt.total for receipt in group], currency.decimal_places)
        amounts.update(zip(identifiers, splits, strict=True))
    return amounts


def _group_positions(positions: Iterable[RecognizedPosition], allowed: set[UUID]) -> dict[UUID, CategoryShare]:
    grouped: dict[UUID, CategoryShare] = {}
    for position in positions:
        if position.category_id not in allowed:
            raise ExpensePreviewUnavailableError("Распознавание вернуло недопустимую категорию")
        share = grouped.setdefault(position.category_id, CategoryShare())
        share.amount += position.amount
        description = position.description.strip()
        if description:
            share.positions.append(description)
    return grouped


def _build_receipt(
    receipt: RecognizedReceipt,
    allowed: set[UUID],
    payment: Decimal | None,
    clarified: bool,
    context: ExpensePreviewContext,
    warnings: list[str],
) -> tuple[PreviewReceipt, dict[UUID, CategoryShare]]:
    currency = context.currency
    if len(allowed) == 1:
        shares = {next(iter(allowed)): CategoryShare(amount=receipt.total)}
    else:
        shares = _group_positions(receipt.positions, allowed)
        if not shares:
            raise ExpensePreviewUnavailableError("Распознавание не вернуло позиции чека")

    receipt_view = PreviewReceipt(id=receipt.id, currency=receipt.currency, total=receipt.total)
    if payment is None and receipt.currency == currency.code:
        unit = Decimal(1).scaleb(-currency.decimal_places)
        if receipt.total == receipt.total.quantize(unit):
            payment = receipt.total
    if payment is None or (not clarified and sum(share.amount for share in shares.values()) != receipt.total):
        receipt_view.needs_clarification = True
        warnings.append(f"Уточните итог или сумму списания для чека {receipt.id}")
        return receipt_view, {}
    receipt_view.wallet_amount = payment
    splits = allocate(payment, [share.amount for share in shares.values()], currency.decimal_places)
    for share, amount in zip(shares.values(), splits, strict=True):
        share.amount = amount
    return receipt_view, shares


def build_expense_preview(
    result: RecognitionResult,
    context: ExpensePreviewContext,
    clarifications: list[ReceiptClarification],
    *,
    allow_topup: bool,
) -> ExpensePreview:
    warnings: list[str] = []
    receipts = {receipt.id: receipt for receipt in result.receipts}
    if len(receipts) != len(result.receipts):
        raise ExpensePreviewUnavailableError("Распознавание вернуло повторяющиеся чеки")
    wallet_payments = _payment_amounts(
        receipts,
        (payment for payment in result.payments if payment.currency == context.currency.code),
        context.currency,
        warnings,
    )
    manual_payments = _payment_amounts(receipts, clarifications, context.currency, warnings)
    wallet_payments.update(manual_payments)
    topup_currency = context.auto_topup_currency
    topup_payments = (
        _payment_amounts(
            receipts,
            (payment for payment in result.payments if payment.currency == topup_currency.code),
            topup_currency,
            warnings,
        )
        if allow_topup and topup_currency is not None
        else {}
    )

    allowed = {category.id for category in context.categories}
    grouped: dict[UUID, CategoryShare] = {}
    receipt_views: list[PreviewReceipt] = []
    for receipt in receipts.values():
        view, shares = _build_receipt(
            receipt, allowed, wallet_payments.get(receipt.id), receipt.id in manual_payments, context, warnings
        )
        receipt_views.append(view)
        topup_amount = topup_payments.get(receipt.id)
        weights = [share.amount for share in shares.values()]
        if topup_currency is not None and topup_amount and sum(weights):
            splits = allocate(topup_amount, weights, topup_currency.decimal_places)
            if not all(splits):
                warnings.append("Для некоторых категорий доля автопополнения после округления равна нулю")
            for share, topup in zip(shares.values(), splits, strict=True):
                share.topup = topup
        elif topup_amount and shares:
            warnings.append("Автопополнение по чеку с нулевой суммой списания требует ручной проверки")
        for category, share in shares.items():
            aggregate = grouped.setdefault(category, CategoryShare())
            aggregate.amount += share.amount
            aggregate.topup += share.topup
            aggregate.positions.extend(share.positions)

    if any(not share.amount for share in grouped.values()):
        warnings.append("Исправьте или исключите категории с нулевой суммой после округления")
    items = [
        ExpensePreviewItem(
            category_id=category,
            amount=share.amount,
            auto_topup_amount=share.topup or None,
            comment=", ".join(share.positions)[:1000] or None,
        )
        for category, share in grouped.items()
    ]
    return ExpensePreview(items, receipt_views, warnings, sum((item.amount for item in items), Decimal(0)))
