from datetime import datetime
from decimal import Decimal
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from core.entities import Transaction
from core.schemas import ExchangeRate
from repositories import ExchangeRateRepository
from tests.infrastructure.test_topup_service import CREATED_AT, leg, make_env


async def test_reads_latest_usable_topup_per_wallet_in_owned_workspace(db_session: AsyncSession) -> None:
    env = await make_env(db_session)
    wallet_without_rate = await env.wallet(env.workspace, env.rub)
    reader = ExchangeRateRepository(db_session)
    await env.transactions.add(
        Transaction(
            id=uuid4(),
            workspace_id=env.workspace.id,
            wallet_id=env.rub_wallet.id,
            category_id=env.expense.id,
            legs=(leg(env.rub, "1"),),
            occurred_at=datetime(2026, 1, 1),
            created_at=CREATED_AT,
        )
    )
    expense = await env.transactions.add(
        Transaction(
            id=uuid4(),
            workspace_id=env.workspace.id,
            wallet_id=env.rub_wallet.id,
            category_id=env.expense.id,
            legs=(leg(env.rub, "1"), leg(env.cny, "2")),
            occurred_at=datetime(2026, 1, 4),
            created_at=CREATED_AT,
        )
    )

    topups = [
        (datetime(2026, 1, 1), (leg(env.cny, "99"), leg(env.rub, "3"))),
        (datetime(2026, 1, 2), (leg(env.cny, "50"), leg(env.rub, "3"))),
        (datetime(2026, 1, 2), (leg(env.cny, "45.01"), leg(env.rub, "3"))),
        (datetime(2026, 1, 4), (leg(env.rub, "10"),)),
    ]
    ids = sorted(uuid4() for _ in topups)
    for index, (occurred_at, legs) in enumerate(topups):
        await env.transactions.add(
            Transaction(
                id=ids[index],
                workspace_id=env.workspace.id,
                wallet_id=env.rub_wallet.id,
                category_id=env.income.id,
                occurred_at=occurred_at,
                created_at=CREATED_AT,
                legs=legs,
                linked_expense_id=expense.id if index == 2 else None,
                exclude_from_analytics=index == 2,
            )
        )

    other_owner = await env.user_()
    assert await reader.read_sources(env.workspace.id, other_owner.id) is None
    result = await reader.read_sources(env.workspace.id, env.user.id)

    assert result is not None
    assert result.workspace_currency.id == env.cny.id
    assert {source.wallet.id: source.wallet.rate for source in result.sources} == {
        env.rub_wallet.id: ExchangeRate(workspace_amount=Decimal("45.01"), wallet_amount=Decimal("3")),
        wallet_without_rate.id: None,
    }
