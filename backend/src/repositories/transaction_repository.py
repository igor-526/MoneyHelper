from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, Row, Select, and_, false, func, insert, or_, select
from sqlalchemy import delete as sa_delete
from sqlalchemy import update as sa_update
from sqlalchemy.ext.asyncio import AsyncSession

from core.entities import CategoryType, Transaction, TransactionLeg
from core.schemas import DatedTopupLegRecord, LegRecord, TagFilter, TopupHistoryBaseline, TopupLegRecord
from models import categories, currencies, transaction_legs, transactions, wallets, workspace_wallets, workspaces


def shared_topup_ids(workspace_id: UUID, *, range_start: datetime | None = None) -> Select[tuple[UUID]]:
    expenses = transactions.alias("usage_expenses")
    expense_categories = categories.alias("usage_categories")
    usage = (
        select(
            func.date_trunc("day", func.min(expenses.c.occurred_at)).label("date_from"),
            (func.date_trunc("day", func.max(expenses.c.occurred_at)) + timedelta(days=1)).label("date_until"),
        )
        .select_from(expenses.join(expense_categories, expense_categories.c.id == expenses.c.category_id))
        .where(
            expenses.c.workspace_id == workspace_id,
            expenses.c.is_rate_only.is_(False),
            expense_categories.c.type == CategoryType.EXPENSE,
        )
        .subquery("workspace_usage")
    )
    query = (
        select(transactions.c.id)
        .select_from(transactions)
        .outerjoin(categories, categories.c.id == transactions.c.category_id)
        .join(wallets, wallets.c.id == transactions.c.wallet_id)
        .join(workspace_wallets, workspace_wallets.c.wallet_id == wallets.c.id)
        .join(workspaces, workspaces.c.id == workspace_wallets.c.workspace_id)
        .join(usage, transactions.c.occurred_at >= usage.c.date_from)
        .where(
            workspace_wallets.c.workspace_id == workspace_id,
            wallets.c.user_id == workspaces.c.user_id,
            wallets.c.base_currency_id == workspaces.c.currency_id,
            transactions.c.occurred_at < usage.c.date_until,
            or_(categories.c.type == CategoryType.INCOME, transactions.c.is_rate_only.is_(True)),
        )
    )
    if range_start is not None:
        query = query.where(usage.c.date_until > range_start)
    return query


def apply_analytics_transaction_filters(
    query: Any,
    *,
    workspace_id: UUID,
    date_from: datetime | None,
    date_to: datetime | None,
    wallet_id: UUID | None = None,
    category_id: UUID | None = None,
    wallet_ids: Sequence[UUID] | None = None,
    category_ids: Sequence[UUID] | None = None,
    include_excluded: bool = False,
    tag_filter: TagFilter | None = None,
) -> Any:
    query = query.where(
        transactions.c.workspace_id == workspace_id,
        transactions.c.linked_expense_id.is_(None),
        transactions.c.is_rate_only.is_(False),
    )
    if date_from is not None:
        query = query.where(transactions.c.occurred_at >= date_from)
    if date_to is not None:
        query = query.where(transactions.c.occurred_at <= date_to)
    if wallet_id is not None:
        query = query.where(transactions.c.wallet_id == wallet_id)
    if category_id is not None:
        query = query.where(transactions.c.category_id == category_id)
    if wallet_ids is not None:
        query = query.where(transactions.c.wallet_id.in_(wallet_ids))
    if category_ids is not None:
        query = query.where(transactions.c.category_id.in_(category_ids))
    if not include_excluded:
        query = query.where(transactions.c.exclude_from_analytics.is_(False))
    return _apply_tag_filter(query, tag_filter)


def _apply_tag_filter(query: Any, tag_filter: TagFilter | None) -> Any:
    if tag_filter is None or not tag_filter.is_active:
        return query
    if tag_filter.is_empty_match:
        return query.where(false())
    conditions: list[ColumnElement[bool]] = []
    if tag_filter.tags:
        conditions.append(transactions.c.tags.overlap(list(tag_filter.tags)))
    if tag_filter.untagged:
        conditions.append(func.cardinality(transactions.c.tags) == 0)
    return query.where(or_(*conditions))


def _map_row(row: Row[Any], legs: tuple[TransactionLeg, ...]) -> Transaction:
    return Transaction(
        id=row.id,
        workspace_id=row.workspace_id,
        wallet_id=row.wallet_id,
        category_id=row.category_id,
        legs=legs,
        occurred_at=row.occurred_at,
        comment=row.comment,
        tags=tuple(row.tags),
        exclude_from_analytics=row.exclude_from_analytics,
        linked_expense_id=row.linked_expense_id,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _prior_topups(
    workspace_id: UUID,
    date_from: datetime,
    baseline: TopupHistoryBaseline,
    include_excluded: bool,
    tag_filter: TagFilter | None = None,
) -> Select[tuple[UUID]]:
    workspace_leg = transaction_legs.alias("baseline_workspace_leg")
    wallet_leg = transaction_legs.alias("baseline_wallet_leg")
    query = (
        select(transactions.c.id)
        .select_from(transactions)
        .join(wallets, wallets.c.id == transactions.c.wallet_id)
        .join(
            workspace_leg,
            and_(
                workspace_leg.c.transaction_id == transactions.c.id,
                workspace_leg.c.currency_id == baseline.workspace_currency_id,
                workspace_leg.c.amount > 0,
            ),
        )
        .join(
            wallet_leg,
            and_(
                wallet_leg.c.transaction_id == transactions.c.id,
                wallet_leg.c.currency_id == wallets.c.currency_id,
                wallet_leg.c.amount > 0,
            ),
        )
        .where(
            transactions.c.id.in_(shared_topup_ids(workspace_id, range_start=date_from)),
            transactions.c.wallet_id.in_(tuple(baseline.wallet_currencies)),
            transactions.c.occurred_at < date_from,
        )
        .distinct(transactions.c.wallet_id)
        .order_by(transactions.c.wallet_id, transactions.c.occurred_at.desc(), transactions.c.id.desc())
    )
    if not include_excluded:
        query = query.where(transactions.c.exclude_from_analytics.is_(False))
    if tag_filter is not None and tag_filter.is_active:
        query = query.where(
            transactions.c.workspace_id == workspace_id,
            transactions.c.is_rate_only.is_(False),
        )
        query = _apply_tag_filter(query, tag_filter)
    return query


class TransactionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, transaction: Transaction) -> Transaction:
        await self._session.execute(
            insert(transactions).values(
                id=transaction.id,
                workspace_id=transaction.workspace_id,
                wallet_id=transaction.wallet_id,
                category_id=transaction.category_id,
                occurred_at=transaction.occurred_at,
                comment=transaction.comment,
                tags=list(transaction.tags),
                exclude_from_analytics=transaction.exclude_from_analytics,
                linked_expense_id=transaction.linked_expense_id,
                created_at=transaction.created_at,
                updated_at=transaction.updated_at,
            )
        )
        await self._insert_legs(transaction.id, transaction.legs)
        return await self.get_by_id(transaction.id, transaction.workspace_id) or transaction

    async def get_by_id(self, transaction_id: UUID, workspace_id: UUID) -> Transaction | None:
        row = (
            await self._session.execute(
                select(transactions).where(
                    transactions.c.id == transaction_id,
                    transactions.c.workspace_id == workspace_id,
                    transactions.c.is_rate_only.is_(False),
                )
            )
        ).first()
        if row is None:
            return None
        legs = await self._load_legs(transaction_id)
        return _map_row(row, legs)

    async def list_linked_topups(self, workspace_id: UUID, expense_ids: Sequence[UUID]) -> dict[UUID, Transaction]:
        if not expense_ids:
            return {}
        rows = (
            await self._session.execute(
                select(transactions).where(
                    transactions.c.workspace_id == workspace_id,
                    transactions.c.linked_expense_id.in_(expense_ids),
                    transactions.c.is_rate_only.is_(False),
                )
            )
        ).all()
        legs = await self._load_legs_map([row.id for row in rows])
        return {row.linked_expense_id: _map_row(row, legs[row.id]) for row in rows}

    # Методы с возвращаемым типом `list[...]` объявлены раньше `list`/`count` в теле класса:
    # имя `list` внутри тела класса начинает ссылаться на одноимённый метод сразу после его определения
    # (Python вычисляет аннотации `def` эагерно в пространстве имён класса), поэтому bare-аннотация
    # `-> list[LegRecord]` ниже перестала бы резолвиться к встроенному generic-типу, если бы шла после
    # `async def list(...)` (тот же приём уже применён в `tests/fakes/transaction_repository.py`).
    async def list_tags(self, workspace_id: UUID, *, type: CategoryType | None = None) -> list[str]:
        joined: Any = transactions
        if type is not None:
            joined = joined.join(categories, categories.c.id == transactions.c.category_id)
        inner = (
            select(func.unnest(transactions.c.tags).label("tag"))
            .select_from(joined)
            .where(transactions.c.workspace_id == workspace_id, transactions.c.is_rate_only.is_(False))
        )
        if type is not None:
            inner = inner.where(categories.c.type == type)
        tags_subq = inner.subquery()
        query = select(tags_subq.c.tag).distinct().order_by(tags_subq.c.tag.asc())
        return list((await self._session.execute(query)).scalars())

    async def list_legs_for_analytics(
        self,
        workspace_id: UUID,
        *,
        date_from: datetime | None,
        date_to: datetime | None,
        wallet_id: UUID | None,
        category_id: UUID | None,
        currency_id: UUID | None,
        type: CategoryType | None,
        wallet_ids: Sequence[UUID] | None = None,
        category_ids: Sequence[UUID] | None = None,
        include_excluded: bool = False,
        tag_filter: TagFilter | None = None,
    ) -> list[LegRecord]:
        query = select(
            transactions.c.wallet_id,
            transactions.c.category_id,
            transaction_legs.c.currency_id,
            transaction_legs.c.amount,
            transactions.c.occurred_at,
            categories.c.type,
        ).select_from(
            transaction_legs.join(transactions, transactions.c.id == transaction_legs.c.transaction_id).join(
                categories, categories.c.id == transactions.c.category_id
            )
        )
        query = apply_analytics_transaction_filters(
            query,
            workspace_id=workspace_id,
            date_from=date_from,
            date_to=date_to,
            wallet_id=wallet_id,
            category_id=category_id,
            wallet_ids=wallet_ids,
            category_ids=category_ids,
            include_excluded=include_excluded,
            tag_filter=tag_filter,
        )
        if currency_id is not None:
            query = query.where(transaction_legs.c.currency_id == currency_id)
        if type is not None:
            query = query.where(categories.c.type == type)
        rows = await self._session.execute(query)
        return [
            LegRecord(
                wallet_id=row.wallet_id,
                category_id=row.category_id,
                currency_id=row.currency_id,
                amount=row.amount,
                category_type=row.type,
                occurred_at=row.occurred_at,
            )
            for row in rows
        ]

    async def list_topup_legs_for_rates(
        self,
        workspace_id: UUID,
        *,
        wallet_id: UUID | None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        include_excluded: bool = True,
    ) -> list[TopupLegRecord]:
        query = (
            select(transaction_legs.c.transaction_id, transaction_legs.c.currency_id, transaction_legs.c.amount)
            .select_from(transaction_legs.join(transactions, transactions.c.id == transaction_legs.c.transaction_id))
            .where(transactions.c.id.in_(shared_topup_ids(workspace_id)))
        )
        query = self._apply_filters(
            query, wallet_id=wallet_id, category_id=None, type=None, date_from=date_from, date_to=date_to
        )
        if not include_excluded:
            query = query.where(transactions.c.exclude_from_analytics.is_(False))
        rows = await self._session.execute(query)
        return [
            TopupLegRecord(transaction_id=row.transaction_id, currency_id=row.currency_id, amount=row.amount)
            for row in rows
        ]

    async def list_dated_topup_legs(
        self,
        workspace_id: UUID,
        *,
        date_from: datetime | None,
        date_to: datetime | None,
        include_excluded: bool = False,
        wallet_ids: Sequence[UUID] | None = None,
        baseline: TopupHistoryBaseline | None = None,
        tag_filter: TagFilter | None = None,
    ) -> list[DatedTopupLegRecord]:
        query = (
            select(
                transaction_legs.c.transaction_id,
                transaction_legs.c.currency_id,
                transaction_legs.c.amount,
                transactions.c.occurred_at,
                transactions.c.wallet_id,
            )
            .select_from(transaction_legs.join(transactions, transactions.c.id == transaction_legs.c.transaction_id))
            .where(transactions.c.id.in_(shared_topup_ids(workspace_id)))
        )
        if tag_filter is not None and tag_filter.is_active:
            query = query.where(
                transactions.c.workspace_id == workspace_id,
                transactions.c.is_rate_only.is_(False),
            )
            query = _apply_tag_filter(query, tag_filter)
        if date_from is not None:
            start: ColumnElement[bool] = transactions.c.occurred_at >= date_from
            if baseline is not None:
                prior = _prior_topups(workspace_id, date_from, baseline, include_excluded, tag_filter)
                start = or_(start, transactions.c.id.in_(prior))
            query = query.where(start)
        if date_to is not None:
            query = query.where(transactions.c.occurred_at <= date_to)
        if not include_excluded:
            query = query.where(transactions.c.exclude_from_analytics.is_(False))
        if wallet_ids is not None:
            query = query.where(transactions.c.wallet_id.in_(wallet_ids))
        rows = await self._session.execute(query)
        return [
            DatedTopupLegRecord(
                wallet_id=row.wallet_id,
                transaction_id=row.transaction_id,
                currency_id=row.currency_id,
                amount=row.amount,
                occurred_at=row.occurred_at,
            )
            for row in rows
        ]

    async def list(
        self,
        workspace_id: UUID,
        *,
        wallet_id: UUID | None,
        category_id: UUID | None,
        type: CategoryType | None,
        date_from: datetime | None,
        date_to: datetime | None,
        wallet_ids: Sequence[UUID] | None = None,
        category_ids: Sequence[UUID] | None = None,
        comment_query: str | None = None,
        tag_filter: TagFilter | None = None,
        limit: int,
        offset: int,
    ) -> list[Transaction]:
        query = self._filtered_query(
            workspace_id,
            wallet_id=wallet_id,
            category_id=category_id,
            type=type,
            date_from=date_from,
            wallet_ids=wallet_ids,
            category_ids=category_ids,
            comment_query=comment_query,
            tag_filter=tag_filter,
            date_to=date_to,
        )
        rows = (
            await self._session.execute(
                query.order_by(transactions.c.occurred_at.desc(), transactions.c.id.desc()).limit(limit).offset(offset)
            )
        ).all()
        if not rows:
            return []
        legs_by_transaction = await self._load_legs_map([row.id for row in rows])
        return [_map_row(row, legs_by_transaction.get(row.id, ())) for row in rows]

    async def count(
        self,
        workspace_id: UUID,
        *,
        wallet_id: UUID | None,
        category_id: UUID | None,
        type: CategoryType | None,
        date_from: datetime | None,
        date_to: datetime | None,
        wallet_ids: Sequence[UUID] | None = None,
        category_ids: Sequence[UUID] | None = None,
        comment_query: str | None = None,
        tag_filter: TagFilter | None = None,
    ) -> int:
        joined: Any = transactions
        if type is not None:
            joined = joined.join(categories, transactions.c.category_id == categories.c.id)
        query = (
            select(func.count())
            .select_from(joined)
            .where(transactions.c.workspace_id == workspace_id, transactions.c.is_rate_only.is_(False))
        )
        query = self._apply_filters(
            query,
            wallet_id=wallet_id,
            category_id=category_id,
            type=type,
            date_from=date_from,
            wallet_ids=wallet_ids,
            category_ids=category_ids,
            comment_query=comment_query,
            tag_filter=tag_filter,
            date_to=date_to,
        )
        return (await self._session.execute(query)).scalar_one()

    async def update(
        self,
        transaction_id: UUID,
        workspace_id: UUID,
        *,
        wallet_id: UUID,
        category_id: UUID,
        legs: Sequence[TransactionLeg],
        occurred_at: datetime,
        comment: str | None,
        now: datetime,
        exclude_from_analytics: bool = False,
        tags: Sequence[str] = (),
    ) -> Transaction | None:
        result = await self._session.execute(
            sa_update(transactions)
            .where(
                transactions.c.id == transaction_id,
                transactions.c.workspace_id == workspace_id,
                transactions.c.is_rate_only.is_(False),
            )
            .values(
                wallet_id=wallet_id,
                category_id=category_id,
                occurred_at=occurred_at,
                comment=comment,
                tags=list(tags),
                updated_at=now,
                exclude_from_analytics=exclude_from_analytics,
            )
            .returning(transactions.c.id)
        )
        if result.first() is None:
            return None
        await self._session.execute(
            sa_delete(transaction_legs).where(transaction_legs.c.transaction_id == transaction_id)
        )
        await self._insert_legs(transaction_id, legs)
        return await self.get_by_id(transaction_id, workspace_id)

    async def lock_operations(self, workspace_id: UUID, ids: Sequence[UUID]) -> None:
        await self._session.execute(
            select(transactions.c.id)
            .where(
                transactions.c.workspace_id == workspace_id,
                transactions.c.id.in_(ids),
                transactions.c.is_rate_only.is_(False),
            )
            .order_by(transactions.c.id)
            .with_for_update()
        )

    async def move_operations(self, workspace_id: UUID, ids: Sequence[UUID], category_id: UUID, now: datetime) -> None:
        await self._session.execute(
            sa_update(transactions)
            .where(
                transactions.c.workspace_id == workspace_id,
                transactions.c.id.in_(ids),
                transactions.c.is_rate_only.is_(False),
            )
            .values(category_id=category_id, updated_at=now)
        )

    async def set_operations_tags(
        self,
        workspace_id: UUID,
        updates: Mapping[UUID, Sequence[str]],
        now: datetime,
        *,
        sync_linked_topups: bool = False,
    ) -> None:
        for operation_id, operation_tags in updates.items():
            tags_list = list(operation_tags)
            await self._session.execute(
                sa_update(transactions)
                .where(
                    transactions.c.workspace_id == workspace_id,
                    transactions.c.id == operation_id,
                    transactions.c.is_rate_only.is_(False),
                )
                .values(tags=tags_list, updated_at=now)
            )
            if sync_linked_topups:
                await self._session.execute(
                    sa_update(transactions)
                    .where(
                        transactions.c.workspace_id == workspace_id,
                        transactions.c.linked_expense_id == operation_id,
                        transactions.c.is_rate_only.is_(False),
                    )
                    .values(tags=tags_list, updated_at=now)
                )

    async def delete(self, transaction_id: UUID, workspace_id: UUID) -> bool:
        result = await self._session.execute(
            sa_delete(transactions)
            .where(
                transactions.c.id == transaction_id,
                transactions.c.workspace_id == workspace_id,
                transactions.c.is_rate_only.is_(False),
            )
            .returning(transactions.c.id)
        )
        return result.first() is not None

    async def references_wallet(self, wallet_id: UUID) -> bool:
        return (
            await self._session.execute(
                select(transactions.c.id).where(transactions.c.wallet_id == wallet_id).limit(1)
            )
        ).first() is not None

    async def _insert_legs(self, transaction_id: UUID, legs: Sequence[TransactionLeg]) -> None:
        if not legs:
            return
        await self._session.execute(
            insert(transaction_legs),
            [{"transaction_id": transaction_id, "currency_id": leg.currency_id, "amount": leg.amount} for leg in legs],
        )

    async def _load_legs(self, transaction_id: UUID) -> tuple[TransactionLeg, ...]:
        return (await self._load_legs_map([transaction_id])).get(transaction_id, ())

    async def _load_legs_map(self, transaction_ids: Sequence[UUID]) -> dict[UUID, tuple[TransactionLeg, ...]]:
        if not transaction_ids:
            return {}
        rows = await self._session.execute(
            select(transaction_legs.c.transaction_id, transaction_legs.c.currency_id, transaction_legs.c.amount)
            .select_from(transaction_legs.join(currencies, transaction_legs.c.currency_id == currencies.c.id))
            .where(transaction_legs.c.transaction_id.in_(transaction_ids))
            .order_by(transaction_legs.c.transaction_id, currencies.c.code)
        )
        grouped: dict[UUID, list[TransactionLeg]] = defaultdict(list)
        for row in rows:
            grouped[row.transaction_id].append(TransactionLeg(currency_id=row.currency_id, amount=row.amount))
        return {transaction_id: tuple(legs) for transaction_id, legs in grouped.items()}

    def _filtered_query(
        self,
        workspace_id: UUID,
        *,
        wallet_id: UUID | None,
        category_id: UUID | None,
        type: CategoryType | None,
        date_from: datetime | None,
        date_to: datetime | None,
        wallet_ids: Sequence[UUID] | None = None,
        category_ids: Sequence[UUID] | None = None,
        comment_query: str | None = None,
        tag_filter: TagFilter | None = None,
    ) -> Any:
        joined: Any = transactions
        if type is not None:
            joined = joined.join(categories, transactions.c.category_id == categories.c.id)
        query = (
            select(transactions)
            .select_from(joined)
            .where(transactions.c.workspace_id == workspace_id, transactions.c.is_rate_only.is_(False))
        )
        return self._apply_filters(
            query,
            wallet_id=wallet_id,
            category_id=category_id,
            type=type,
            date_from=date_from,
            wallet_ids=wallet_ids,
            category_ids=category_ids,
            comment_query=comment_query,
            tag_filter=tag_filter,
            date_to=date_to,
        )

    def _apply_filters(
        self,
        query: Any,
        *,
        wallet_id: UUID | None,
        category_id: UUID | None,
        type: CategoryType | None,
        date_from: datetime | None,
        date_to: datetime | None,
        wallet_ids: Sequence[UUID] | None = None,
        category_ids: Sequence[UUID] | None = None,
        comment_query: str | None = None,
        tag_filter: TagFilter | None = None,
    ) -> Any:
        if wallet_id is not None:
            query = query.where(transactions.c.wallet_id == wallet_id)
        if category_id is not None:
            query = query.where(transactions.c.category_id == category_id)
        if type is not None:
            query = query.where(categories.c.type == type)
        if date_from is not None:
            query = query.where(transactions.c.occurred_at >= date_from)
        if date_to is not None:
            query = query.where(transactions.c.occurred_at <= date_to)
        if wallet_ids is not None:
            query = query.where(transactions.c.wallet_id.in_(wallet_ids))
        if category_ids is not None:
            query = query.where(transactions.c.category_id.in_(category_ids))
        if comment_query:
            query = query.where(transactions.c.comment.icontains(comment_query, autoescape=True))
        return _apply_tag_filter(query, tag_filter)
