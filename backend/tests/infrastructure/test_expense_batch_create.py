import asyncio
from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from core.entities import CategoryType
from core.exceptions import NotFoundError
from core.schemas.expense_batch_create import ExpenseBatchCreate, ExpenseBatchItem
from core.services.expense_batch_create import ExpenseBatchService
from models import currencies, users
from repositories.expense_batch_request import ExpenseBatchRequestRepository
from tests.infrastructure.test_expense_service import Environment
from utils.id_generator import UuidGenerator


def _service(env: Environment) -> ExpenseBatchService:
    return ExpenseBatchService(env.workspaces, ExpenseBatchRequestRepository(env.session), env.service)


def _body(wallet_id: UUID, category_id: UUID) -> ExpenseBatchCreate:
    return ExpenseBatchCreate(
        wallet_id=wallet_id,
        occurred_at=datetime(2026, 12, 3, 12),
        items=[ExpenseBatchItem(category_id=category_id, amount=Decimal(12), auto_topup_amount=Decimal(1080))],
    )


async def test_failed_second_row_rolls_back_first_expense_topup_and_claim(db_session: AsyncSession) -> None:
    env = Environment(db_session, UuidGenerator())
    await env.setup()
    wallet = await env.wallets.add(
        env.rub_wallet.model_copy(update={"id": uuid4(), "auto_topup_category_id": env.income.id})
    )
    second_category = await env.category(env.workspace, CategoryType.EXPENSE)
    key = uuid4()
    valid = _body(wallet.id, env.expense.id)
    invalid = valid.model_copy(
        update={"items": [*valid.items, ExpenseBatchItem(category_id=uuid4(), amount=Decimal(8))]}
    )
    arguments = (env.workspace.id, env.user.id, key)
    with pytest.raises(NotFoundError):
        async with db_session.begin_nested():
            await _service(env).create(*arguments, invalid)

    _, expenses = await env.service.list_transactions(
        env.workspace.id, wallet_id=None, category_id=None, date_from=None, date_to=None, limit=100, offset=0
    )
    assert expenses == 0
    valid.items.append(ExpenseBatchItem(category_id=second_category.id, amount=Decimal(8)))
    ids = await _service(env).create(*arguments, valid)
    assert len(ids) == 2
    assert len(await env.transactions.list_linked_topups(env.workspace.id, ids)) == 1


async def test_concurrent_confirmations_commit_the_same_ids(engine: AsyncEngine) -> None:
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    async with sessions.begin() as session:
        env = Environment(session, UuidGenerator())
        await env.setup()
        wallet = await env.wallets.add(
            env.rub_wallet.model_copy(update={"id": uuid4(), "auto_topup_category_id": env.income.id})
        )
    key = uuid4()
    body = _body(wallet.id, env.expense.id)

    async def confirm() -> list[UUID]:
        async with sessions.begin() as session:
            return await _service(Environment(session, UuidGenerator())).create(
                env.workspace.id, env.user.id, key, body
            )

    try:
        first, second = await asyncio.wait_for(asyncio.gather(confirm(), confirm()), timeout=10)
        assert len(first) == 1
        assert first == second
        async with sessions() as session:
            verify = Environment(session, UuidGenerator())
            _, expenses = await verify.service.list_transactions(
                env.workspace.id, wallet_id=None, category_id=None, date_from=None, date_to=None, limit=100, offset=0
            )
            assert expenses == 1
            assert len(await verify.transactions.list_linked_topups(env.workspace.id, first)) == 1
    finally:
        async with sessions.begin() as session:
            await session.execute(delete(users).where(users.c.id == env.user.id))
            await session.execute(delete(currencies).where(currencies.c.id.in_([env.cny.id, env.rub.id])))
