from collections.abc import Sequence

from sqlalchemy import exists, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from core.entities import Icon
from models import icons


class IconRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_names(self) -> list[str]:
        rows = await self._session.execute(select(icons.c.name).order_by(icons.c.name))
        return list(rows.scalars())

    async def exists(self, name: str) -> bool:
        return bool((await self._session.execute(select(exists().where(icons.c.name == name)))).scalar_one())

    async def upsert_many(self, icons_: Sequence[Icon]) -> None:
        if not icons_:
            return
        statement = insert(icons).values([{"id": icon.id, "name": icon.name} for icon in icons_])
        statement = statement.on_conflict_do_update(
            index_elements=[icons.c.id],
            set_={"name": statement.excluded.name},
        )
        await self._session.execute(statement)
