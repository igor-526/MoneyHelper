import asyncio
import json
from collections.abc import AsyncIterator
from pathlib import Path
from uuid import UUID

import pytest
from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from core.entities import Icon
from core.services import IconService
from models import currencies, icons
from repositories import IconRepository
from seeds import SEED_DEFINITIONS
from utils.seeding import SEEDING_LOCK_KEY, SeedDefinition, SeedSource, run_seeding

pytestmark = pytest.mark.infrastructure
ICON_SEED_PATH = Path(__file__).resolve().parents[2] / "src" / "seeds" / "icons.json"


@pytest.fixture(autouse=True)
async def cleanup_dictionaries(engine: AsyncEngine) -> AsyncIterator[None]:
    yield
    async with engine.connect() as connection:
        await connection.execute(delete(currencies))
        await connection.execute(delete(icons))
        await connection.commit()


async def test_run_seeding_creates_expected_currencies(engine: AsyncEngine) -> None:
    await run_seeding(engine, SEED_DEFINITIONS)

    async with engine.connect() as connection:
        rows = (await connection.execute(select(currencies).order_by(currencies.c.code))).all()

    assert [row.code for row in rows] == ["CNY", "RUB", "USDT", "VND"]
    assert rows[-1].id == UUID("ffeb1495-a030-43bf-a7d4-dd5031e3b9de")
    assert rows[-1].decimal_places == 0


async def test_seeded_icons_are_read_by_name_after_repeated_seeding(engine: AsyncEngine) -> None:
    source = await asyncio.to_thread(ICON_SEED_PATH.read_text, encoding="utf-8")
    expected = {UUID(row["id"]): row["name"] for row in json.loads(source)}
    await run_seeding(engine, SEED_DEFINITIONS)
    await run_seeding(engine, SEED_DEFINITIONS)

    async with AsyncSession(engine) as session:
        rows = await session.execute(select(icons.c.id, icons.c.name))
        assert {row.id: row.name for row in rows} == expected
        repository = IconRepository(session)
        assert await IconService(repository).list_icon_names() == sorted(expected.values())
        assert await repository.exists("wallet")
        assert not await repository.exists("unknown-test-icon")


async def test_run_seeding_twice_does_not_duplicate(engine: AsyncEngine) -> None:
    await run_seeding(engine, SEED_DEFINITIONS)
    await run_seeding(engine, SEED_DEFINITIONS)

    async with engine.connect() as connection:
        rows = (await connection.execute(select(currencies))).all()

    assert len(rows) == 4


async def test_invalid_source_rolls_back_previous_sources(engine: AsyncEngine, tmp_path: Path) -> None:
    path = tmp_path / "invalid.json"
    await asyncio.to_thread(path.write_text, '[{"name": "wallet"}]', encoding="utf-8")
    invalid = SeedDefinition(
        source=SeedSource(path=path, parse_row=Icon.model_validate), repository_factory=IconRepository
    )

    with pytest.raises(ValueError, match="требуется явный UUID"):
        await run_seeding(engine, [*SEED_DEFINITIONS, invalid])

    async with engine.connect() as connection:
        assert (await connection.execute(select(currencies))).first() is None
        assert (await connection.execute(select(icons))).first() is None


async def test_advisory_lock_blocks_concurrent_seeding(engine: AsyncEngine) -> None:
    async with engine.connect() as lock_connection:
        await lock_connection.execute(text("SELECT pg_advisory_lock(hashtext(:key))"), {"key": SEEDING_LOCK_KEY})

        task = asyncio.create_task(run_seeding(engine, SEED_DEFINITIONS))
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(asyncio.shield(task), timeout=0.5)

        async with engine.connect() as probe_connection:
            acquired = (
                await probe_connection.execute(
                    text("SELECT pg_try_advisory_lock(hashtext(:key)) AS acquired"), {"key": SEEDING_LOCK_KEY}
                )
            ).scalar_one()
        assert acquired is False

        await lock_connection.execute(text("SELECT pg_advisory_unlock(hashtext(:key))"), {"key": SEEDING_LOCK_KEY})

    await asyncio.wait_for(task, timeout=5)

    async with engine.connect() as probe_connection:
        acquired_after = (
            await probe_connection.execute(
                text("SELECT pg_try_advisory_lock(hashtext(:key)) AS acquired"), {"key": SEEDING_LOCK_KEY}
            )
        ).scalar_one()
        assert acquired_after is True
        await probe_connection.execute(text("SELECT pg_advisory_unlock(hashtext(:key))"), {"key": SEEDING_LOCK_KEY})
