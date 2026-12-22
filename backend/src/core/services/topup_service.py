from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from core.entities import (
    OPERATION_TIMEZONE,
    Category,
    CategoryType,
    Transaction,
    TransactionLeg,
    Wallet,
    parse_operation_tags,
)
from core.exceptions import ClientError, ConflictError, NotFoundError
from core.protocols.repositories import (
    CategoryByIdReaderProtocol,
    CurrencyByIdReaderProtocol,
    TransactionStoreProtocol,
    WalletByIdReaderProtocol,
    WorkspaceCurrencyReaderProtocol,
)
from core.protocols.strategies import TopupLegsRuleProtocol
from core.schemas import TagFilter

from .money_validation_service import MoneyValidationService
from .operation_batch_service import OperationBatchService
from .operation_kind_service import OperationKindService
from .transaction_files_service import TransactionFilesService

NOT_FOUND_MESSAGE = "Пополнение не найдено"
WORKSPACE_NOT_FOUND_MESSAGE = "Воркспейс не найден"
WALLET_NOT_FOUND_MESSAGE = "Кошелёк не найден"
CATEGORY_NOT_FOUND_MESSAGE = "Категория не найдена"


class TopupService:
    def __init__(
        self,
        transactions: TransactionStoreProtocol,
        wallets: WalletByIdReaderProtocol,
        categories: CategoryByIdReaderProtocol,
        currencies: CurrencyByIdReaderProtocol,
        workspaces: WorkspaceCurrencyReaderProtocol,
        legs_rules: Sequence[TopupLegsRuleProtocol],
        *,
        batch: OperationBatchService,
        kinds: OperationKindService,
        money: MoneyValidationService,
        files: TransactionFilesService,
    ) -> None:
        self._transactions = transactions
        self._wallets = wallets
        self._categories = categories
        self._currencies = currencies
        self._workspaces = workspaces
        self._legs_rules = legs_rules
        self.batch = batch
        self._kinds = kinds
        self._money = money
        self._files = files

    async def create_topup(
        self,
        workspace_id: UUID,
        *,
        wallet_id: UUID,
        category_id: UUID,
        legs: Sequence[TransactionLeg],
        occurred_at: datetime | None,
        comment: str | None = None,
        exclude_from_analytics: bool = False,
        file_ids: Sequence[UUID] = (),
        tags: Sequence[str] = (),
    ) -> Transaction:
        normalized_tags = parse_operation_tags(tags)
        await self._validate_topup_input(workspace_id, wallet_id=wallet_id, category_id=category_id, legs=legs)
        validated_files = await self._files.validate(workspace_id, file_ids)
        now = datetime.now(UTC)
        topup = Transaction(
            workspace_id=workspace_id,
            wallet_id=wallet_id,
            category_id=category_id,
            legs=tuple(legs),
            occurred_at=occurred_at or datetime.now(OPERATION_TIMEZONE).replace(tzinfo=None),
            comment=comment,
            tags=normalized_tags,
            exclude_from_analytics=exclude_from_analytics,
            created_at=now,
        )
        stored = await self._transactions.add(topup)
        if validated_files:
            await self._files.replace(stored.id, validated_files)
        return self._files.with_direct_files(stored, validated_files)

    async def get_topup(self, topup_id: UUID, workspace_id: UUID) -> Transaction:
        topup = await self._get_income(topup_id, workspace_id)
        return (await self._files.with_files([topup]))[0]

    async def _get_income(self, topup_id: UUID, workspace_id: UUID) -> Transaction:
        topup = await self._kinds.get_of_type(topup_id, workspace_id, CategoryType.INCOME)
        if topup is None:
            raise NotFoundError(NOT_FOUND_MESSAGE)
        return topup

    async def list_topups(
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
            type=CategoryType.INCOME,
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
            type=CategoryType.INCOME,
            date_from=date_from,
            wallet_ids=wallet_ids,
            category_ids=category_ids,
            comment_query=comment_query,
            tag_filter=tag_filter,
            date_to=date_to,
        )
        currency_id = await self._workspaces.get_currency_id(workspace_id)
        if currency_id is not None:
            items = [topup.model_copy(update={"workspace_amount": topup.amount_in(currency_id)}) for topup in items]
        return await self._files.with_files(items), total

    async def update_topup(
        self,
        topup_id: UUID,
        workspace_id: UUID,
        *,
        wallet_id: UUID,
        category_id: UUID,
        legs: Sequence[TransactionLeg],
        occurred_at: datetime | None,
        comment: str | None = None,
        exclude_from_analytics: bool = False,
        file_ids: Sequence[UUID] = (),
        tags: Sequence[str] = (),
    ) -> Transaction:
        current = await self._get_income(topup_id, workspace_id)
        if current.linked_expense_id is not None:
            raise ConflictError("Автопополнение изменяется через связанный расход")
        normalized_tags = parse_operation_tags(tags)
        await self._validate_topup_input(workspace_id, wallet_id=wallet_id, category_id=category_id, legs=legs)
        validated_files = await self._files.validate(workspace_id, file_ids)
        now = datetime.now(UTC)
        topup = await self._transactions.update(
            topup_id,
            workspace_id,
            wallet_id=wallet_id,
            category_id=category_id,
            legs=tuple(legs),
            occurred_at=occurred_at or datetime.now(OPERATION_TIMEZONE).replace(tzinfo=None),
            comment=comment,
            tags=normalized_tags,
            exclude_from_analytics=exclude_from_analytics,
            now=now,
        )
        if topup is None:
            raise NotFoundError(NOT_FOUND_MESSAGE)
        await self._files.replace(topup.id, validated_files)
        return self._files.with_direct_files(topup, validated_files)

    async def delete_topup(self, topup_id: UUID, workspace_id: UUID) -> None:
        current = await self._get_income(topup_id, workspace_id)
        if current.linked_expense_id is not None:
            raise ConflictError("Автопополнение изменяется через связанный расход")
        deleted = await self._transactions.delete(topup_id, workspace_id)
        if not deleted:
            raise NotFoundError(NOT_FOUND_MESSAGE)

    async def _validate_topup_input(
        self, workspace_id: UUID, *, wallet_id: UUID, category_id: UUID, legs: Sequence[TransactionLeg]
    ) -> None:
        wallet = await self._wallets.get_by_id(wallet_id, workspace_id)
        if wallet is None:
            raise NotFoundError(WALLET_NOT_FOUND_MESSAGE)
        category = await self._categories.get_by_id(category_id, workspace_id)
        if category is None:
            raise NotFoundError(CATEGORY_NOT_FOUND_MESSAGE)
        self._ensure_income_category(category)
        await self._ensure_legs_match_currencies(workspace_id, wallet, legs)
        for leg in legs:
            await self._money.validate_leg_amount(leg.currency_id, leg.amount)

    @staticmethod
    def _ensure_income_category(category: Category) -> None:
        if category.type is not CategoryType.INCOME:
            raise ClientError("Пополнение возможно только с категорией дохода")

    async def _ensure_legs_match_currencies(
        self, workspace_id: UUID, wallet: Wallet, legs: Sequence[TransactionLeg]
    ) -> None:
        workspace_currency_id = await self._workspaces.get_currency_id(workspace_id)
        if workspace_currency_id is None:
            raise NotFoundError(WORKSPACE_NOT_FOUND_MESSAGE)
        leg_currency_ids = [leg.currency_id for leg in legs]
        if len(leg_currency_ids) != len(set(leg_currency_ids)):
            raise ClientError("Валюта в пополнении указана более одного раза")
        rule = next(rule for rule in self._legs_rules if rule.applies(workspace_currency_id, wallet.currency_id))
        required = rule.required_currency_ids(workspace_currency_id, wallet.currency_id)
        actual = frozenset(leg_currency_ids)
        if actual == required:
            return
        parts = []
        if required - actual:
            parts.append(f"отсутствуют ноги для валют: {await self._currency_codes_text(required - actual)}")
        if actual - required:
            parts.append(f"лишние валюты в ногах: {await self._currency_codes_text(actual - required)}")
        raise ClientError("; ".join(parts))

    async def _currency_codes_text(self, currency_ids: frozenset[UUID]) -> str:
        codes = []
        for currency_id in currency_ids:
            currency = await self._currencies.get_by_id(currency_id)
            codes.append(currency.code if currency is not None else str(currency_id))
        return ", ".join(sorted(codes))
