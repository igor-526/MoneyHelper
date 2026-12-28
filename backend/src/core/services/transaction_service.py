from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from core.entities import (
    OPERATION_TIMEZONE,
    CategoryType,
    Currency,
    Transaction,
    TransactionLeg,
    Wallet,
    parse_operation_tags,
)
from core.exceptions import ClientError, NotFoundError
from core.protocols.repositories import (
    CategoryTreeLockerProtocol,
    CurrencyByIdReaderProtocol,
    ExpenseStoreProtocol,
    WalletByIdReaderProtocol,
    WorkspaceCurrencyReaderProtocol,
)
from core.schemas import TagFilter
from core.schemas.api import ExpensePositionCompatibleInput, ExpensePositionInput, ExpensePositionUpdate

from .expense_equivalent_service import ExpenseEquivalentService
from .expense_position_service import ExpensePositionService
from .money_validation_service import MoneyValidationService
from .operation_batch_service import OperationBatchService
from .operation_kind_service import OperationKindService
from .transaction_files_service import TransactionFilesService

NOT_FOUND_MESSAGE = "Операция не найдена"
WALLET_NOT_FOUND_MESSAGE = "Кошелёк не найден"
CATEGORY_NOT_FOUND_MESSAGE = "Категория не найдена"
INCOME_REJECTED_MESSAGE = "Доход создаётся пополнением кошелька, а не операцией"


class TransactionService:
    def __init__(
        self,
        transactions: ExpenseStoreProtocol,
        wallets: WalletByIdReaderProtocol,
        categories: CategoryTreeLockerProtocol,
        currencies: CurrencyByIdReaderProtocol,
        workspaces: WorkspaceCurrencyReaderProtocol,
        *,
        batch: OperationBatchService,
        kinds: OperationKindService,
        money: MoneyValidationService,
        files: TransactionFilesService,
        equivalent: ExpenseEquivalentService,
        positions: ExpensePositionService,
    ) -> None:
        self._transactions = transactions
        self._wallets = wallets
        self._categories = categories
        self._currencies = currencies
        self.batch = batch
        self._kinds = kinds
        self._money = money
        self._files = files
        self._workspaces = workspaces
        self._equivalent = equivalent
        self._positions = positions

    async def create_transaction(
        self,
        workspace_id: UUID,
        *,
        wallet_id: UUID,
        category_id: UUID,
        amount: Decimal,
        occurred_at: datetime | None,
        comment: str | None = None,
        exclude_from_analytics: bool = False,
        auto_topup_amount: Decimal | None = None,
        file_ids: Sequence[UUID] = (),
        tags: Sequence[str] = (),
        positions: Sequence[ExpensePositionInput | ExpensePositionCompatibleInput] = (),
    ) -> Transaction:
        normalized_tags = parse_operation_tags(tags)
        if auto_topup_amount is not None:
            await self._categories.lock_tree(workspace_id)
        wallet, currency = await self._validate_transaction_input(
            workspace_id, wallet_id=wallet_id, category_id=category_id, amount=amount
        )
        prepared_positions = await self._positions.prepare(workspace_id, positions, currency)
        validated_files = await self._files.validate(workspace_id, file_ids)
        topup_legs = await self._auto_topup_legs(wallet, amount, auto_topup_amount)
        now = datetime.now(UTC)
        transaction = Transaction(
            workspace_id=workspace_id,
            wallet_id=wallet_id,
            category_id=category_id,
            legs=(TransactionLeg(currency_id=wallet.currency_id, amount=amount),),
            occurred_at=occurred_at or datetime.now(OPERATION_TIMEZONE).replace(tzinfo=None),
            comment=comment,
            tags=normalized_tags,
            exclude_from_analytics=exclude_from_analytics,
            created_at=now,
        )
        stored = await self._transactions.add(transaction)
        synced = await self._sync_topup(stored, wallet.auto_topup_category_id, topup_legs, auto_topup_amount, now)
        if validated_files:
            await self._files.replace(synced.id, validated_files)
        synced = await self._positions.replace(synced, (), prepared_positions)
        return self._files.with_direct_files(synced, validated_files)

    async def get_transaction(self, transaction_id: UUID, workspace_id: UUID) -> Transaction:
        transaction = await self._get_expense(transaction_id, workspace_id)
        resolved = await self._with_equivalent(workspace_id, [transaction])
        enriched = await self._files.with_files(resolved)
        positioned = await self._positions.with_positions(workspace_id, enriched)
        return positioned[0]

    async def _get_expense(self, transaction_id: UUID, workspace_id: UUID) -> Transaction:
        transaction = await self._kinds.get_of_type(transaction_id, workspace_id, CategoryType.EXPENSE)
        if transaction is None:
            raise NotFoundError(NOT_FOUND_MESSAGE)
        return transaction

    async def list_transactions(
        self,
        workspace_id: UUID,
        *,
        wallet_id: UUID | None,
        category_id: UUID | None,
        date_from: datetime | None,
        date_to: datetime | None,
        wallet_ids: Sequence[UUID] | None = None,
        category_ids: Sequence[UUID] | None = None,
        comment_query: str | None = None,
        tag_filter: TagFilter | None = None,
        limit: int,
        offset: int,
    ) -> tuple[list[Transaction], int]:
        if date_from is not None and date_to is not None and date_from > date_to:
            raise ClientError("date_from не может быть позже date_to")
        items = await self._transactions.list(
            workspace_id,
            wallet_id=wallet_id,
            category_id=category_id,
            type=CategoryType.EXPENSE,
            date_from=date_from,
            wallet_ids=wallet_ids,
            category_ids=category_ids,
            comment_query=comment_query,
            tag_filter=tag_filter,
            date_to=date_to,
            limit=limit,
            offset=offset,
        )
        total = await self._transactions.count(
            workspace_id,
            wallet_id=wallet_id,
            category_id=category_id,
            type=CategoryType.EXPENSE,
            date_from=date_from,
            wallet_ids=wallet_ids,
            category_ids=category_ids,
            comment_query=comment_query,
            tag_filter=tag_filter,
            date_to=date_to,
        )
        resolved = await self._with_equivalent(workspace_id, items)
        enriched = await self._files.with_files(resolved)
        return await self._positions.with_positions(workspace_id, enriched), total

    async def update_transaction(
        self,
        transaction_id: UUID,
        workspace_id: UUID,
        *,
        wallet_id: UUID,
        category_id: UUID,
        amount: Decimal,
        occurred_at: datetime | None,
        comment: str | None = None,
        exclude_from_analytics: bool = False,
        auto_topup_amount: Decimal | None = None,
        file_ids: Sequence[UUID] = (),
        tags: Sequence[str] = (),
        positions: Sequence[ExpensePositionUpdate] | None = None,
    ) -> Transaction:
        normalized_tags = parse_operation_tags(tags)
        if auto_topup_amount is not None:
            await self._categories.lock_tree(workspace_id)
        await self._transactions.lock_operations(workspace_id, [transaction_id])
        current = await self._get_expense(transaction_id, workspace_id)
        (current,) = await self._positions.with_positions(workspace_id, [current])
        wallet, currency = await self._validate_transaction_input(
            workspace_id, wallet_id=wallet_id, category_id=category_id, amount=amount
        )
        prepared_positions = await self._positions.prepare_update(current, positions, currency)
        validated_files = await self._files.validate(workspace_id, file_ids)
        topup_legs = await self._auto_topup_legs(wallet, amount, auto_topup_amount)
        now = datetime.now(UTC)
        transaction = await self._transactions.update(
            transaction_id,
            workspace_id,
            wallet_id=wallet_id,
            category_id=category_id,
            legs=(TransactionLeg(currency_id=wallet.currency_id, amount=amount),),
            occurred_at=occurred_at or datetime.now(OPERATION_TIMEZONE).replace(tzinfo=None),
            comment=comment,
            tags=normalized_tags,
            exclude_from_analytics=exclude_from_analytics,
            now=now,
        )
        if transaction is None:
            raise NotFoundError(NOT_FOUND_MESSAGE)
        synced = await self._sync_topup(transaction, wallet.auto_topup_category_id, topup_legs, auto_topup_amount, now)
        await self._files.replace(synced.id, validated_files)
        if positions is not None:
            synced = await self._positions.replace(synced, current.positions, prepared_positions)
        else:
            synced = synced.model_copy(update={"positions": prepared_positions})
        return self._files.with_direct_files(synced, validated_files)

    async def delete_transaction(self, transaction_id: UUID, workspace_id: UUID) -> None:
        await self._get_expense(transaction_id, workspace_id)
        deleted = await self._transactions.delete(transaction_id, workspace_id)
        if not deleted:
            raise NotFoundError(NOT_FOUND_MESSAGE)

    async def _with_equivalent(self, workspace_id: UUID, transactions: list[Transaction]) -> list[Transaction]:
        if not transactions:
            return transactions
        currency = await self._workspace_currency(workspace_id)
        return (
            transactions if currency is None else await self._equivalent.resolve(workspace_id, currency, transactions)
        )

    async def _workspace_currency(self, workspace_id: UUID) -> Currency | None:
        currency_id = await self._workspaces.get_currency_id(workspace_id)
        return await self._currencies.get_by_id(currency_id) if currency_id is not None else None

    async def _auto_topup_legs(
        self, wallet: Wallet, amount: Decimal, topup_amount: Decimal | None
    ) -> tuple[TransactionLeg, ...]:
        if topup_amount is None:
            return ()
        if wallet.auto_topup_category_id is None:
            raise ClientError("Для кошелька не включено автопополнение")
        workspace_currency = await self._workspace_currency(wallet.workspace_id)
        if workspace_currency is None:
            raise NotFoundError("Валюта воркспейса не найдена")
        if workspace_currency.id == wallet.currency_id:
            raise ClientError("Валюты кошелька и автопополнения должны отличаться")
        await self._money.validate_leg_amount(workspace_currency.id, topup_amount)
        return (
            TransactionLeg(currency_id=wallet.currency_id, amount=amount),
            TransactionLeg(currency_id=workspace_currency.id, amount=topup_amount),
        )

    async def _sync_topup(
        self,
        expense: Transaction,
        category_id: UUID | None,
        legs: tuple[TransactionLeg, ...],
        topup_amount: Decimal | None,
        now: datetime,
    ) -> Transaction:
        linked = (await self._transactions.list_linked_topups(expense.workspace_id, [expense.id])).get(expense.id)
        if category_id is None or not legs:
            if linked is not None:
                await self._transactions.delete(linked.id, expense.workspace_id)
            return expense
        if linked is None:
            await self._transactions.add(
                Transaction(
                    workspace_id=expense.workspace_id,
                    wallet_id=expense.wallet_id,
                    category_id=category_id,
                    legs=legs,
                    occurred_at=expense.occurred_at,
                    comment=expense.comment,
                    tags=expense.tags,
                    exclude_from_analytics=expense.exclude_from_analytics,
                    linked_expense_id=expense.id,
                    created_at=now,
                )
            )
        else:
            await self._transactions.update(
                linked.id,
                expense.workspace_id,
                wallet_id=expense.wallet_id,
                category_id=category_id,
                legs=legs,
                occurred_at=expense.occurred_at,
                comment=expense.comment,
                tags=expense.tags,
                exclude_from_analytics=expense.exclude_from_analytics,
                now=now,
            )
        return expense.model_copy(update={"auto_topup_amount": topup_amount, "workspace_amount": topup_amount})

    async def _validate_transaction_input(
        self, workspace_id: UUID, *, wallet_id: UUID, category_id: UUID, amount: Decimal
    ) -> tuple[Wallet, Currency]:
        wallet = await self._wallets.get_by_id(wallet_id, workspace_id)
        if wallet is None:
            raise NotFoundError(WALLET_NOT_FOUND_MESSAGE)
        category = await self._categories.get_by_id(category_id, workspace_id)
        if category is None:
            raise NotFoundError(CATEGORY_NOT_FOUND_MESSAGE)
        if category.type is not CategoryType.EXPENSE:
            raise ClientError(INCOME_REJECTED_MESSAGE)
        currency = await self._money.validate_leg_amount(wallet.currency_id, amount)
        return wallet, currency
