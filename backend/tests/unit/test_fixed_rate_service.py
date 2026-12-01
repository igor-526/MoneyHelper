from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from core.entities import Currency, Wallet, Workspace
from core.exceptions import ClientError, NotFoundError
from core.protocols.fixed_rate import FixedRateFilters
from core.services.fixed_rate import FixedRateService
from tests.fakes import (
    InMemoryCurrencyRepository,
    InMemoryWalletRepository,
    InMemoryWorkspaceRepository,
    SequentialIdGenerator,
)
from tests.fakes.fixed_rate_repository import InMemoryFixedRateRepository


async def test_fixed_rate_source_must_be_foreign_and_belong_to_selected_workspace() -> None:
    workspace_id, base_id, foreign_id = uuid4(), uuid4(), uuid4()
    wallets = InMemoryWalletRepository()
    workspaces = InMemoryWorkspaceRepository()
    currencies = InMemoryCurrencyRepository()
    rates = InMemoryFixedRateRepository(wallets)
    service = FixedRateService(rates, wallets, workspaces, currencies, SequentialIdGenerator())
    created_at = datetime(2026, 11, 30, tzinfo=UTC)
    await workspaces.add(
        Workspace(id=workspace_id, user_id=uuid4(), currency_id=base_id, name="Воркспейс", created_at=created_at)
    )
    await currencies.upsert_many([Currency(id=foreign_id, code="CNY", name="Юань", decimal_places=2)])
    wallet = await wallets.add(
        Wallet(
            id=uuid4(),
            workspace_id=workspace_id,
            currency_id=base_id,
            name="Кошелёк",
            icon="wallet",
            created_at=created_at,
        )
    )

    async def create_for(target_workspace: UUID) -> None:
        await service.create(
            target_workspace,
            wallet_id=wallet.id,
            target_currency_id=foreign_id,
            rate=Decimal("7.2"),
            occurred_at=datetime(2026, 11, 30),
        )

    with pytest.raises(ClientError, match="основной валюты"):
        await create_for(workspace_id)
    with pytest.raises(NotFoundError, match="Воркспейс"):
        await create_for(uuid4())
    assert await service.list(workspace_id, FixedRateFilters(), limit=20, offset=0) == ([], 0)


async def test_fixed_rate_history_rejects_inverted_dates() -> None:
    wallets = InMemoryWalletRepository()
    service = FixedRateService(
        InMemoryFixedRateRepository(wallets),
        wallets,
        InMemoryWorkspaceRepository(),
        InMemoryCurrencyRepository(),
        SequentialIdGenerator(),
    )
    filters = FixedRateFilters(date_from=datetime(2026, 11, 30), date_to=datetime(2026, 11, 29))

    with pytest.raises(ClientError, match="date_from"):
        await service.list(uuid4(), filters, limit=20, offset=0)
