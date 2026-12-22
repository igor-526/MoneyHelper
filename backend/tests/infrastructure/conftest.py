from collections.abc import AsyncIterator
from uuid import uuid4

import pytest
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from core.entities import Currency, Icon
from models import icons
from repositories import IconRepository
from settings import settings
from tests.infrastructure.database import TestDatabaseError, prepare_test_database
from tests.infrastructure.factories import make_workspace_currency


@pytest.fixture(scope="session")
def prepared_database() -> None:
    try:
        prepare_test_database()
    except TestDatabaseError as exc:
        pytest.fail(str(exc), pytrace=False)


@pytest.fixture
async def engine(prepared_database: None) -> AsyncIterator[AsyncEngine]:
    # NullPool: соединения asyncpg нельзя делить между event loop разных тестов.
    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    yield engine
    await engine.dispose()


@pytest.fixture
async def db_session(engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    async with engine.connect() as connection:
        transaction = await connection.begin()
        session = AsyncSession(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
            autoflush=False,
        )
        try:
            yield session
        finally:
            await session.close()
            await transaction.rollback()


@pytest.fixture
async def test_icon(engine: AsyncEngine) -> AsyncIterator[Icon]:
    icon = Icon(name=f"test-{uuid4().hex}")
    async with AsyncSession(engine) as session, session.begin():
        await IconRepository(session).upsert_many([icon])
    try:
        yield icon
    finally:
        async with engine.begin() as connection:
            await connection.execute(delete(icons).where(icons.c.id == icon.id))


@pytest.fixture
async def workspace_currency(db_session: AsyncSession) -> Currency:
    return await make_workspace_currency(db_session)
