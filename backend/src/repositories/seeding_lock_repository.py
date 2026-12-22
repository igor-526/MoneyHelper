from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


class SeedingLockRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def acquire(self, key: str) -> None:
        await self._session.execute(text("SELECT pg_advisory_xact_lock(hashtext(:key))"), {"key": key})
