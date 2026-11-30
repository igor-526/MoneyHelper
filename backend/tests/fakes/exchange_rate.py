from uuid import UUID

from core.protocols.exchange_rate import WorkspaceExchangeSources


class InMemoryExchangeRateReader:
    def __init__(self, by_owner: dict[tuple[UUID, UUID], WorkspaceExchangeSources]) -> None:
        self._by_owner = by_owner

    async def read_sources(self, workspace_id: UUID, user_id: UUID) -> WorkspaceExchangeSources | None:
        return self._by_owner.get((workspace_id, user_id))
