from uuid import UUID

from core.entities.base import Entity, TimestampMixin


class Wallet(Entity, TimestampMixin):
    workspace_id: UUID
    name: str
    icon: str
    currency_id: UUID
    auto_topup_category_id: UUID | None = None
    workspace_count: int = 1
