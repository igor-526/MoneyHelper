from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import Field

from .base import Entity

PRODUCT_GROUP_NAME_LENGTH = 100


class Product(Entity):
    """Товар воркспейса — уникальное наименование позиций расходов."""

    workspace_id: UUID = Field(description="Идентификатор воркспейса-владельца")
    name: str = Field(description="Наименование товара в исходном виде")
    created_at: datetime = Field(description="Момент создания (UTC)")


class ProductStats(Product):
    """Товар со статистикой покупок по видимым расходам."""

    purchase_count: int = Field(description="Число позиций расходов с этим товаром")
    last_purchase_date: datetime | None = Field(default=None, description="Дата последней покупки")
    last_amount: Decimal | None = Field(default=None, description="Стоимость последней позиции")
    last_quantity: Decimal | None = Field(default=None, description="Количество в последней позиции")
    last_unit: str | None = Field(default=None, description="Единица измерения последней позиции")
    last_currency_code: str | None = Field(default=None, description="Код валюты последней позиции")
    group_count: int = Field(description="Число групп, в которые входит товар")


class ProductGroup(Entity):
    """Группа товаров и других групп."""

    workspace_id: UUID = Field(description="Идентификатор воркспейса-владельца")
    name: str = Field(description="Название группы")
    created_at: datetime = Field(description="Момент создания (UTC)")


class ProductGroupStats(ProductGroup):
    """Группа с числом прямых детей и родителей."""

    product_count: int = Field(description="Число прямых товаров")
    group_count: int = Field(description="Число прямых подгрупп")
    parent_count: int = Field(description="Число родительских групп")
