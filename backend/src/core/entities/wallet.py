from uuid import UUID

from pydantic import Field

from .base import Entity, TimestampMixin


class Wallet(Entity, TimestampMixin):
    """Кошелёк в одной валюте, подключённый к воркспейсу."""

    workspace_id: UUID = Field(description="Идентификатор текущего воркспейса")
    name: str = Field(description="Название кошелька")
    icon: str = Field(description="Имя иконки Lucide в kebab-case")
    currency_id: UUID = Field(description="Идентификатор валюты кошелька")
    auto_topup_category_id: UUID | None = Field(default=None, description="Идентификатор категории автопополнения")
    workspace_count: int = Field(default=1, description="Число воркспейсов, к которым подключён кошелёк")
