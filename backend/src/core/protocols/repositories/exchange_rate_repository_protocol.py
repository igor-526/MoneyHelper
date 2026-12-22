from typing import Protocol
from uuid import UUID

from core.schemas import WorkspaceExchangeSources


class ExchangeRateReaderProtocol(Protocol):
    async def read_sources(self, workspace_id: UUID, user_id: UUID) -> WorkspaceExchangeSources | None: ...
