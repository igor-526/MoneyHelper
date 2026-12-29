import asyncio
import hashlib
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from core.entities import StoredFile
from core.exceptions import ClientError, ConflictError, NotFoundError
from core.schemas import (
    ExpensePreviewContext,
    ExpensePreviewJobFile,
    ExpensePreviewJobInput,
    ExpensePreviewJobResult,
    RecognitionCategory,
)
from core.schemas.api import (
    ExpensePositionCompatibleInput,
    ExpensePreviewBlock,
    ExpensePreviewConfirm,
    ExpensePreviewConfirmBlock,
    ExpensePreviewConfirmItem,
    ExpensePreviewItem,
    ExpensePreviewJobRequest,
    ExpensePreviewOut,
)
from core.services import ExpensePreviewConfirmationService
from models import (
    currencies,
    expense_positions,
    expense_preview_job_files,
    expense_preview_job_inputs,
    expense_preview_outbox,
    files,
    transactions,
    users,
    workspace_wallets,
)
from repositories import ExpensePreviewJobRepository
from tests.infrastructure.test_expense_service import Environment


async def seed_file(env: Environment, name: str = "receipt.png") -> StoredFile:
    file_id = uuid4()
    stored_name = f"{file_id.hex[:8]}_{name}"
    stored = StoredFile(
        id=file_id,
        workspace_id=env.workspace.id,
        original_filename=name,
        stored_filename=stored_name,
        storage_key=f"{env.workspace.id}/{stored_name}",
        content_type="image/png",
        size_bytes=128,
        image_width=10,
        image_height=10,
        is_animated=False,
        created_at=datetime.now(UTC),
    )
    assert await env.files.try_create(stored)
    return stored


async def seed_job(
    repository: ExpensePreviewJobRepository,
    env: Environment,
    *,
    auto_topup: Decimal | None = None,
    file_count: int = 1,
    qr: bool = False,
) -> tuple[UUID, ExpensePreviewOut, list[StoredFile], datetime]:
    amount = Decimal(12)
    wallet = env.rub_wallet if auto_topup is not None else env.cny_wallet
    currency = env.rub if auto_topup is not None else env.cny
    base_currency = env.cny if auto_topup is not None else None
    now = datetime.now(UTC)
    seeded_files = [await seed_file(env, f"receipt_{idx}.png") for idx in range(file_count)]
    job_files = tuple(
        ExpensePreviewJobFile(file_id=item.id, storage_key=item.storage_key, content_type=item.content_type)
        for item in seeded_files
    )
    job_id = await repository.enqueue(
        job_id=uuid4(),
        workspace_id=env.workspace.id,
        user_id=env.user.id,
        key=uuid4(),
        fingerprint="test",
        data=ExpensePreviewJobInput(
            request=ExpensePreviewJobRequest(wallet_id=wallet.id, wallet_amount=amount, auto_topup_amount=auto_topup),
            context=ExpensePreviewContext(
                currency=currency,
                auto_topup_currency=base_currency,
                categories=(RecognitionCategory(id=env.expense.id, path=env.expense.name),),
                auto_topup_category_id=wallet.auto_topup_category_id,
            ),
            files=job_files,
            qrraw="t=20261207T1200&s=100.00&fn=1234567890123456&i=1&fp=2&n=1" if qr else None,
        ),
        now=now,
    )
    assert await repository.start(job_id, now) is not None
    result = ExpensePreviewJobResult(
        wallet_id=wallet.id,
        wallet_amount=amount,
        currency=currency.code,
        auto_topup_amount=auto_topup,
        auto_topup_currency=base_currency.code if base_currency is not None else None,
        auto_topup_category_id=wallet.auto_topup_category_id,
        blocks=[
            ExpensePreviewBlock(
                id="1",
                occurred_at=None,
                currency="RUB" if qr else "VND",
                receipt_total=Decimal(100 if qr else 100000),
                items=[ExpensePreviewItem(category_id=env.expense.id, amount=amount)],
                needs_wallet_amount=False,
            ),
        ],
        warnings=[],
    )
    return job_id, result, seeded_files, now


def confirmation_body(category_id: UUID, auto_topup: Decimal | None = None) -> ExpensePreviewConfirm:
    return ExpensePreviewConfirm(
        blocks=[
            ExpensePreviewConfirmBlock(
                id="1",
                occurred_at=date(2026, 12, 7),
                wallet_amount=Decimal(12),
                items=[
                    ExpensePreviewConfirmItem(
                        category_id=category_id, amount=Decimal(12), auto_topup_amount=auto_topup
                    )
                ],
            )
        ]
    )


async def cleanup(
    sessions: async_sessionmaker[AsyncSession], env: Environment, seeded_file_ids: list[UUID] | None = None
) -> None:
    async with sessions.begin() as session:
        await session.execute(delete(users).where(users.c.id == env.user.id))
        await session.execute(delete(currencies).where(currencies.c.id.in_([env.cny.id, env.rub.id])))
        if seeded_file_ids:
            await session.execute(delete(files).where(files.c.id.in_(seeded_file_ids)))


@pytest.mark.parametrize("first_action", ["delete", "confirm"])
@pytest.mark.parametrize("qr", [False, True])
async def test_confirmation_and_delete_are_mutually_exclusive(
    engine: AsyncEngine, first_action: str, qr: bool
) -> None:
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    async with sessions.begin() as session:
        env = Environment(session)
        await env.setup()
        repository = ExpensePreviewJobRepository(session)
        job_id, result, seeded_files, started_at = await seed_job(repository, env, file_count=0 if qr else 2, qr=qr)
        await repository.finish(job_id, result=result, error=None, started_at=started_at)

    args = env.workspace.id, env.user.id, job_id
    key = uuid4()
    body = confirmation_body(env.expense.id)
    changed = confirmation_body(uuid4())

    def confirm_service(session: AsyncSession) -> ExpensePreviewConfirmationService:
        return ExpensePreviewConfirmationService(ExpensePreviewJobRepository(session), Environment(session).service)

    async def delete_job() -> None:
        async with sessions.begin() as session:
            await ExpensePreviewJobRepository(session).remove(*args)

    async def confirm_job() -> list[UUID]:
        async with sessions.begin() as session:
            return await confirm_service(session).confirm(*args, key, body)

    try:
        competing: asyncio.Task[list[UUID]] | asyncio.Task[None]
        async with sessions.begin() as session:
            if first_action == "delete":
                await ExpensePreviewJobRepository(session).remove(*args)
                competing = asyncio.create_task(confirm_job())
            else:
                ids = await confirm_service(session).confirm(*args, key, body)
                competing = asyncio.create_task(delete_job())
            await asyncio.sleep(0.05)
            assert not competing.done()
        with pytest.raises(NotFoundError if first_action == "delete" else ConflictError):
            await asyncio.wait_for(competing, timeout=5)

        async with sessions.begin() as session:
            jobs, count = await ExpensePreviewJobRepository(session).list_jobs(env.workspace.id, env.user.id, 20, 0)
            assert (jobs, count) == ([], 0)
            txs, total = await Environment(session).service.list_transactions(
                env.workspace.id,
                wallet_id=None,
                category_id=None,
                date_from=None,
                date_to=None,
                limit=20,
                offset=0,
            )
            if first_action == "delete":
                assert total == 0
            else:
                assert total == 1
                assert [item.id for item in txs[0].files] == [f.id for f in seeded_files]
                remaining_job_files = await session.scalar(
                    select(func.count())
                    .select_from(expense_preview_job_files)
                    .where(expense_preview_job_files.c.job_id == job_id)
                )
                assert remaining_job_files == 0
                with pytest.raises(ConflictError):
                    await ExpensePreviewJobRepository(session).read_result(*args)
                assert await confirm_service(session).confirm(*args, key, body) == ids
                with pytest.raises(ConflictError):
                    await confirm_service(session).confirm(*args, key, changed)
    finally:
        await cleanup(sessions, env, [f.id for f in seeded_files])


@pytest.mark.parametrize("qr", [False, True])
async def test_deleted_running_job_cannot_be_restored(db_session: AsyncSession, qr: bool) -> None:
    env = Environment(db_session)
    await env.setup()
    repository = ExpensePreviewJobRepository(db_session)
    job_id, result, _, started_at = await seed_job(repository, env, file_count=0 if qr else 1, qr=qr)

    assert await repository.is_running(job_id, started_at)
    await repository.remove(env.workspace.id, env.user.id, job_id)
    assert not await repository.is_running(job_id, started_at)
    assert not await repository.save_extracted(job_id, started_at, [])
    await repository.finish(job_id, result=result, error=None, started_at=started_at)
    with pytest.raises(NotFoundError):
        await repository.read_result(env.workspace.id, env.user.id, job_id)
    for table in (expense_preview_job_inputs, expense_preview_outbox, expense_preview_job_files):
        statement = select(func.count()).select_from(table).where(table.c.job_id == job_id)
        assert await db_session.scalar(statement) == 0


async def test_confirmation_rejects_wallet_currency_changed_since_preview(db_session: AsyncSession) -> None:
    env = Environment(db_session)
    await env.setup()
    repository = ExpensePreviewJobRepository(db_session)
    job_id, result, _, started_at = await seed_job(repository, env)
    await repository.finish(job_id, result=result, error=None, started_at=started_at)
    await env.wallets.update(
        env.cny_wallet.id,
        env.workspace.id,
        name=env.cny_wallet.name,
        icon=env.cny_wallet.icon,
        currency_id=env.rub.id,
        now=datetime.now(UTC),
    )

    service = ExpensePreviewConfirmationService(repository, env.service)
    with pytest.raises(ConflictError, match="Валюта кошелька изменилась"):
        await service.confirm(env.workspace.id, env.user.id, job_id, uuid4(), confirmation_body(env.expense.id))


async def test_concurrent_confirmations_create_linked_topups(engine: AsyncEngine) -> None:
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    total = Decimal("36.15")
    seeded_ids: list[UUID] = []
    async with sessions.begin() as session:
        env = Environment(session)
        await env.setup()
        env.rub_wallet = await env.wallets.add(
            env.rub_wallet.model_copy(update={"id": uuid4(), "auto_topup_category_id": env.income.id})
        )
        repository = ExpensePreviewJobRepository(session)
        first, result, first_files, started_at = await seed_job(repository, env, auto_topup=total)
        second, another, second_files, second_started_at = await seed_job(repository, env, auto_topup=total)
        seeded_ids.extend(f.id for f in [*first_files, *second_files])
        await repository.finish(first, result=result, error=None, started_at=started_at)
        await repository.finish(second, result=another, error=None, started_at=second_started_at)

    def confirm_service(session: AsyncSession) -> ExpensePreviewConfirmationService:
        return ExpensePreviewConfirmationService(ExpensePreviewJobRepository(session), Environment(session).service)

    async def confirm(job: UUID) -> UUID:
        async with sessions.begin() as session:
            saved = await confirm_service(session).confirm(
                env.workspace.id, env.user.id, job, uuid4(), confirmation_body(env.expense.id, total)
            )
            return saved[0]

    try:
        async with sessions.begin() as session:
            wrong_total = confirmation_body(env.expense.id, Decimal("36.14"))
            with pytest.raises(ClientError, match="Итог эквивалентов"):
                await confirm_service(session).confirm(env.workspace.id, env.user.id, first, uuid4(), wrong_total)

        ids = await asyncio.wait_for(asyncio.gather(confirm(first), confirm(second)), timeout=5)
        async with sessions() as session:
            linked = await Environment(session).transactions.list_linked_topups(env.workspace.id, ids)
            assert set(linked) == set(ids)
            for topup in linked.values():
                assert {(leg.currency_id, leg.amount) for leg in topup.legs} == {
                    (env.cny.id, total),
                    (env.rub.id, Decimal(12)),
                }
    finally:
        await cleanup(sessions, env, seeded_ids)


async def test_confirmation_rejects_removed_auto_topup_configuration(db_session: AsyncSession) -> None:
    env = Environment(db_session)
    await env.setup()
    env.rub_wallet = await env.wallets.add(
        env.rub_wallet.model_copy(update={"id": uuid4(), "auto_topup_category_id": env.income.id})
    )
    repository = ExpensePreviewJobRepository(db_session)
    auto_topup = Decimal(36)
    job, result, _, started_at = await seed_job(repository, env, auto_topup=auto_topup)
    await repository.finish(job, result=result, error=None, started_at=started_at)
    await db_session.execute(
        update(workspace_wallets)
        .where(
            workspace_wallets.c.workspace_id == env.workspace.id,
            workspace_wallets.c.wallet_id == env.rub_wallet.id,
        )
        .values(auto_topup_category_id=None)
    )

    service = ExpensePreviewConfirmationService(repository, env.service)
    with pytest.raises(ConflictError, match="Настройки автопополнения изменились"):
        await service.confirm(
            env.workspace.id, env.user.id, job, uuid4(), confirmation_body(env.expense.id, auto_topup)
        )


async def test_confirmation_rolls_back_positions_when_later_expense_is_invalid(db_session: AsyncSession) -> None:
    env = Environment(db_session)
    await env.setup()
    repository = ExpensePreviewJobRepository(db_session)
    job_id, result, _, started_at = await seed_job(repository, env)
    await repository.finish(job_id, result=result, error=None, started_at=started_at)
    body = confirmation_body(env.expense.id)
    body.blocks[0].items[0].amount = Decimal(6)
    row = ExpensePositionCompatibleInput(name="Чай", quantity=Decimal(1), amount=Decimal(3))
    body.blocks[0].items[0].positions = [row]
    second_category = await env.category(env.workspace, env.expense.type)
    body.blocks[0].items.append(
        ExpensePreviewConfirmItem(
            category_id=second_category.id,
            amount=Decimal(6),
            positions=[row.model_copy(update={"amount": Decimal("3.001")})],
        )
    )

    service = ExpensePreviewConfirmationService(repository, env.service)
    key = uuid4()
    with pytest.raises(ClientError, match="Позиция 1"):
        async with db_session.begin_nested():
            await service.confirm(env.workspace.id, env.user.id, job_id, key, body)

    count = await db_session.scalar(
        select(func.count()).select_from(transactions).where(transactions.c.workspace_id == env.workspace.id)
    )
    assert count == 0
    body.blocks[0].items[1].positions = [row]
    ids = await service.confirm(env.workspace.id, env.user.id, job_id, key, body)
    assert len(ids) == 2
    position_count = await db_session.scalar(
        select(func.count()).select_from(expense_positions).where(expense_positions.c.transaction_id.in_(ids))
    )
    assert position_count == 2


async def test_retry_accepts_legacy_confirmation_fingerprint(db_session: AsyncSession) -> None:
    env = Environment(db_session)
    await env.setup()
    repository = ExpensePreviewJobRepository(db_session)
    job_id, result, _, started_at = await seed_job(repository, env)
    await repository.finish(job_id, result=result, error=None, started_at=started_at)
    key, expense_id = uuid4(), uuid4()
    legacy_json = (
        '{"blocks":[{"id":"1","occurred_at":"2026-12-07","wallet_amount":"12","items":['
        f'{{"category_id":"{env.expense.id}","amount":"12","comment":null}}'
        "]}]}"
    )
    await repository.mark_confirmed(
        job_id, key, hashlib.sha256(legacy_json.encode()).hexdigest(), [expense_id], datetime.now(UTC)
    )
    service = ExpensePreviewConfirmationService(repository, env.service)
    assert await service.confirm(
        env.workspace.id, env.user.id, job_id, key, ExpensePreviewConfirm.model_validate_json(legacy_json)
    ) == [expense_id]
    with_empty_positions = legacy_json.replace('"comment":null', '"comment":null,"positions":[]')
    assert await service.confirm(
        env.workspace.id, env.user.id, job_id, key, ExpensePreviewConfirm.model_validate_json(with_empty_positions)
    ) == [expense_id]
