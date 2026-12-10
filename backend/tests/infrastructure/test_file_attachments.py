import asyncio
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from sqlalchemy import delete, func, inspect, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from core.entities import StoredFile
from core.services.file import FileService
from models import (
    currencies,
    files,
    transaction_files,
    users,
    workspaces,
)
from repositories.file import FileRepository, TransactionFileRepository
from tests.fakes import FakeFileUrlBuilder, FixedClock, InMemoryObjectStorage
from tests.infrastructure.test_expense_service import Environment
from utils.id_generator import UuidGenerator

pytestmark = pytest.mark.infrastructure


async def test_migration_creates_file_tables_and_drops_binary_preview_columns(engine: AsyncEngine) -> None:
    def _inspect(sync_conn):
        inspector = inspect(sync_conn)
        return (
            set(inspector.get_table_names()),
            {col["name"] for col in inspector.get_columns("files")},
            {col["name"] for col in inspector.get_columns("transaction_files")},
            {col["name"] for col in inspector.get_columns("expense_preview_job_files")},
            {col["name"] for col in inspector.get_columns("expense_preview_job_inputs")},
        )

    async with engine.connect() as conn:
        tables, file_cols, tx_file_cols, job_file_cols, input_cols = await conn.run_sync(_inspect)

    assert {"files", "transaction_files", "expense_preview_job_files"}.issubset(tables)
    assert {
        "id",
        "workspace_id",
        "stored_filename",
        "storage_key",
        "image_width",
        "image_height",
        "is_animated",
    }.issubset(file_cols)
    assert {"transaction_id", "file_id", "position"} == tx_file_cols
    assert {"job_id", "file_id", "position"} == job_file_cols
    assert "images" not in input_cols
    assert "media_types" not in input_cols
    assert "snapshot" in input_cols


async def test_concurrent_file_uploads_produce_distinct_filenames(engine: AsyncEngine) -> None:
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    storage = InMemoryObjectStorage()
    async with sessions.begin() as session:
        env = Environment(session, UuidGenerator())
        await env.setup()

    created_ids: list[UUID] = []

    async def upload_one() -> str:
        async with sessions.begin() as session:
            repo = FileRepository(session)
            service = FileService(
                files_reader=repo,
                files_writer=repo,
                storage=storage,
                url_builder=FakeFileUrlBuilder(),
                clock=FixedClock(),
                ids=UuidGenerator(),
            )
            attachment = await service.upload(
                env.workspace.id, original_filename="report.pdf", data=b"%PDF-1.7\n1 0 obj"
            )
            created_ids.append(attachment.id)
            return attachment.filename

    try:
        names = await asyncio.wait_for(asyncio.gather(upload_one(), upload_one(), upload_one()), timeout=10)
        assert sorted(names) == ["report.pdf", "report_1.pdf", "report_2.pdf"]
        assert len(storage.objects) == 3
    finally:
        async with sessions.begin() as session:
            await session.execute(delete(users).where(users.c.id == env.user.id))
            await session.execute(delete(currencies).where(currencies.c.id.in_([env.cny.id, env.rub.id])))
            if created_ids:
                await session.execute(delete(files).where(files.c.id.in_(created_ids)))


async def test_workspace_delete_sets_files_workspace_id_null_and_allows_orphan_duplicates(
    db_session: AsyncSession,
) -> None:
    env = Environment(db_session, UuidGenerator())
    await env.setup()
    ws2 = await env.workspace_(env.user)
    repo = FileRepository(db_session)

    f1 = StoredFile(
        id=uuid4(),
        workspace_id=env.workspace.id,
        original_filename="same.pdf",
        stored_filename="same.pdf",
        storage_key=f"{env.workspace.id}/same.pdf",
        content_type="application/pdf",
        size_bytes=16,
        created_at=datetime.now(UTC),
    )
    f2 = StoredFile(
        id=uuid4(),
        workspace_id=ws2.id,
        original_filename="same.pdf",
        stored_filename="same.pdf",
        storage_key=f"{ws2.id}/same.pdf",
        content_type="application/pdf",
        size_bytes=16,
        created_at=datetime.now(UTC),
    )
    assert await repo.try_create(f1)
    assert await repo.try_create(f2)
    assert [item.id for item in await repo.get_by_ids(env.workspace.id, [f1.id, f2.id])] == [f1.id]

    await db_session.execute(delete(workspaces).where(workspaces.c.id.in_([env.workspace.id, ws2.id])))
    rows = (
        await db_session.execute(
            select(files.c.id, files.c.workspace_id, files.c.storage_key).where(files.c.id.in_([f1.id, f2.id]))
        )
    ).all()
    assert len(rows) == 2
    assert all(row.workspace_id is None for row in rows)


async def test_transaction_files_order_batch_read_and_cascade_keeps_files(db_session: AsyncSession) -> None:
    env = Environment(db_session, UuidGenerator())
    await env.setup()
    file_repo = FileRepository(db_session)
    tx_file_repo = TransactionFileRepository(db_session)

    f1 = StoredFile(
        id=uuid4(),
        workspace_id=env.workspace.id,
        original_filename="a.pdf",
        stored_filename="a.pdf",
        storage_key=f"{env.workspace.id}/a.pdf",
        content_type="application/pdf",
        size_bytes=20,
        created_at=datetime.now(UTC),
    )
    f2 = StoredFile(
        id=uuid4(),
        workspace_id=env.workspace.id,
        original_filename="b.pdf",
        stored_filename="b.pdf",
        storage_key=f"{env.workspace.id}/b.pdf",
        content_type="application/pdf",
        size_bytes=24,
        created_at=datetime.now(UTC),
    )
    assert await file_repo.try_create(f1)
    assert await file_repo.try_create(f2)

    tx1 = await env.service.create_transaction(
        env.workspace.id,
        wallet_id=env.cny_wallet.id,
        category_id=env.expense.id,
        amount=Decimal("50"),
        occurred_at=datetime(2026, 12, 10, 12, 0),
        file_ids=[f2.id, f1.id],
    )
    tx2 = await env.service.create_transaction(
        env.workspace.id,
        wallet_id=env.cny_wallet.id,
        category_id=env.expense.id,
        amount=Decimal("70"),
        occurred_at=datetime(2026, 12, 10, 13, 0),
    )
    await tx_file_repo.attach_to_transactions([tx2.id], [f1.id])
    await tx_file_repo.attach_to_transactions([tx2.id], [f1.id])

    by_tx = await tx_file_repo.list_by_transaction_ids([tx1.id, tx2.id])
    assert [item.id for item in by_tx[tx1.id]] == [f2.id, f1.id]
    assert [item.id for item in by_tx[tx2.id]] == [f1.id]

    await env.service.delete_transaction(tx1.id, env.workspace.id)
    remaining_links = await db_session.scalar(
        select(func.count()).select_from(transaction_files).where(transaction_files.c.transaction_id == tx1.id)
    )
    assert remaining_links == 0
    remaining_files = await db_session.scalar(
        select(func.count()).select_from(files).where(files.c.id.in_([f1.id, f2.id]))
    )
    assert remaining_files == 2
