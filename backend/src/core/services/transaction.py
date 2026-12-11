from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from core.entities import CategoryType, Currency, StoredFile, Transaction, TransactionLeg, Wallet
from core.exceptions import ClientError, NotFoundError
from core.protocols import (
    CategoryRepository,
    Clock,
    CurrencyRepository,
    FileLookup,
    FileUrlBuilder,
    IdGenerator,
    OperationClock,
    TransactionFileRepository,
    TransactionRepository,
    WalletRepository,
    WorkspaceCurrencyReader,
)
from core.schemas.tags import TagFilter
from core.services.money_validation import validate_leg_amount
from core.services.operation_batch import OperationBatch
from core.services.operation_equivalent import ExpenseEquivalent
from core.services.tag import parse_operation_tags
from core.services.transaction_files import (
    attach_files_to_transactions,
    to_attachments,
    validate_workspace_files,
)
from core.services.transaction_kind import get_of_type

NOT_FOUND_MESSAGE = "Операция не найдена"
WALLET_NOT_FOUND_MESSAGE = "Кошелёк не найден"
CATEGORY_NOT_FOUND_MESSAGE = "Категория не найдена"
INCOME_REJECTED_MESSAGE = "Доход создаётся пополнением кошелька, а не операцией"


class TransactionService:
    def __init__(
        self,
        transactions: TransactionRepository,
        wallets: WalletRepository,
        categories: CategoryRepository,
        currencies: CurrencyRepository,
        clock: Clock,
        operation_clock: OperationClock,
        ids: IdGenerator,
        workspaces: WorkspaceCurrencyReader,
        *,
        file_reader: FileLookup | None = None,
        transaction_files: TransactionFileRepository | None = None,
        url_builder: FileUrlBuilder | None = None,
    ) -> None:
        self._transactions = transactions
        self._wallets = wallets
        self._categories = categories
        self._currencies = currencies
        self.batch = OperationBatch(transactions, categories, clock, CategoryType.EXPENSE)
        self._clock = clock
        self._operation_clock = operation_clock
        self._ids = ids
        self._workspaces = workspaces
        self._equivalent = ExpenseEquivalent(transactions)
        self._file_reader = file_reader
        self._transaction_files = transaction_files
        self._url_builder = url_builder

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
    ) -> Transaction:
        normalized_tags = parse_operation_tags(tags)
        if auto_topup_amount is not None:
            await self._categories.lock_tree(workspace_id)
        wallet = await self._validate_transaction_input(
            workspace_id, wallet_id=wallet_id, category_id=category_id, amount=amount
        )
        validated_files = await self._validate_files(workspace_id, file_ids)
        topup_legs = await self._auto_topup_legs(wallet, amount, auto_topup_amount)
        now = self._clock.now()
        transaction = Transaction(
            id=self._ids.new(),
            workspace_id=workspace_id,
            wallet_id=wallet_id,
            category_id=category_id,
            legs=(TransactionLeg(currency_id=wallet.currency_id, amount=amount),),
            occurred_at=occurred_at if occurred_at is not None else self._operation_clock.now(),
            comment=comment,
            tags=normalized_tags,
            exclude_from_analytics=exclude_from_analytics,
            created_at=now,
        )
        stored = await self._transactions.add(transaction)
        synced = await self._sync_topup(stored, wallet.auto_topup_category_id, topup_legs, auto_topup_amount, now)
        if validated_files and self._transaction_files is not None:
            await self._transaction_files.replace_for_transaction(synced.id, [f.id for f in validated_files])
        return self._with_direct_files(synced, validated_files)

    async def get_transaction(self, transaction_id: UUID, workspace_id: UUID) -> Transaction:
        transaction = await self._get_expense(transaction_id, workspace_id)
        resolved = await self._with_equivalent(workspace_id, [transaction])
        enriched = await self._with_files(resolved)
        return enriched[0]

    async def _get_expense(self, transaction_id: UUID, workspace_id: UUID) -> Transaction:
        transaction = await get_of_type(
            self._transactions, self._categories, transaction_id, workspace_id, CategoryType.EXPENSE
        )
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
        return await self._with_files(resolved), total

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
    ) -> Transaction:
        normalized_tags = parse_operation_tags(tags)
        if auto_topup_amount is not None:
            await self._categories.lock_tree(workspace_id)
        await self._get_expense(transaction_id, workspace_id)
        wallet = await self._validate_transaction_input(
            workspace_id, wallet_id=wallet_id, category_id=category_id, amount=amount
        )
        validated_files = await self._validate_files(workspace_id, file_ids)
        topup_legs = await self._auto_topup_legs(wallet, amount, auto_topup_amount)
        now = self._clock.now()
        transaction = await self._transactions.update(
            transaction_id,
            workspace_id,
            wallet_id=wallet_id,
            category_id=category_id,
            legs=(TransactionLeg(currency_id=wallet.currency_id, amount=amount),),
            occurred_at=occurred_at if occurred_at is not None else self._operation_clock.now(),
            comment=comment,
            tags=normalized_tags,
            exclude_from_analytics=exclude_from_analytics,
            now=now,
        )
        if transaction is None:
            raise NotFoundError(NOT_FOUND_MESSAGE)
        synced = await self._sync_topup(transaction, wallet.auto_topup_category_id, topup_legs, auto_topup_amount, now)
        if self._transaction_files is not None:
            await self._transaction_files.replace_for_transaction(synced.id, [f.id for f in validated_files])
        return self._with_direct_files(synced, validated_files)

    async def delete_transaction(self, transaction_id: UUID, workspace_id: UUID) -> None:
        await self._get_expense(transaction_id, workspace_id)
        deleted = await self._transactions.delete(transaction_id, workspace_id)
        if not deleted:
            raise NotFoundError(NOT_FOUND_MESSAGE)

    async def _validate_files(self, workspace_id: UUID, file_ids: Sequence[UUID]) -> list[StoredFile]:
        if not file_ids:
            return []
        if self._file_reader is None:
            raise NotFoundError("Файл не найден")
        return await validate_workspace_files(self._file_reader, workspace_id, file_ids)

    def _with_direct_files(self, transaction: Transaction, files: Sequence[StoredFile]) -> Transaction:
        if not files or self._url_builder is None:
            return transaction.model_copy(update={"files": ()})
        return transaction.model_copy(update={"files": to_attachments(files, self._url_builder)})

    async def _with_files(self, transactions: list[Transaction]) -> list[Transaction]:
        if not transactions or self._transaction_files is None or self._url_builder is None:
            return transactions
        return await attach_files_to_transactions(self._transaction_files, self._url_builder, transactions)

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
        await validate_leg_amount(self._currencies, workspace_currency.id, topup_amount)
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
                    id=self._ids.new(),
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
    ) -> Wallet:
        wallet = await self._wallets.get_by_id(wallet_id, workspace_id)
        if wallet is None:
            raise NotFoundError(WALLET_NOT_FOUND_MESSAGE)
        category = await self._categories.get_by_id(category_id, workspace_id)
        if category is None:
            raise NotFoundError(CATEGORY_NOT_FOUND_MESSAGE)
        if category.type is not CategoryType.EXPENSE:
            raise ClientError(INCOME_REJECTED_MESSAGE)
        await validate_leg_amount(self._currencies, wallet.currency_id, amount)
        return wallet
