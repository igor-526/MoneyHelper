import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from core.entities import Entity
from core.protocols.repositories import UpsertRepositoryProtocol
from depends.repositories import get_seeding_lock_repository

SEEDING_LOCK_KEY = "moneyhelper:seeding"


@dataclass(frozen=True)
class SeedSource[T: Entity]:
    path: Path
    parse_row: Callable[[dict[str, Any]], T]


@dataclass(frozen=True)
class SeedDefinition[T: Entity]:
    source: SeedSource[T]
    repository_factory: Callable[[AsyncSession], UpsertRepositoryProtocol[T]]


async def seed_from_json[T: Entity](source: SeedSource[T], repository: UpsertRepositoryProtocol[T]) -> None:
    """DB-агностичная часть: читает JSON, валидирует, вызывает repository.upsert_many. Тестируется на fake."""
    rows = json.loads(source.path.read_text(encoding="utf-8"))
    entities = []
    for index, row in enumerate(rows, start=1):
        raw_id = row.get("id") if isinstance(row, dict) else None
        try:
            if not isinstance(raw_id, str):
                raise ValueError
            seed_id = UUID(raw_id)
        except ValueError as exc:
            raise ValueError(f"{source.path}, запись {index}: требуется явный UUID в поле id") from exc
        entity = source.parse_row(row)
        if entity.id != seed_id:
            raise ValueError(f"{source.path}, запись {index}: id сущности не совпадает с UUID из JSON")
        entities.append(entity)
    await repository.upsert_many(entities)


async def run_seeding(engine: AsyncEngine, definitions: Sequence[SeedDefinition[Any]]) -> None:
    """Инфраструктурная часть: один advisory lock на весь набор источников, вызывается из lifespan."""
    async with AsyncSession(engine, expire_on_commit=False, autoflush=False) as session, session.begin():
        await get_seeding_lock_repository(session).acquire(SEEDING_LOCK_KEY)
        for definition in definitions:
            await seed_from_json(definition.source, definition.repository_factory(session))
