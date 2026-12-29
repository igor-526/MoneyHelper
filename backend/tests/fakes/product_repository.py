from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from core.entities import Product, ProductGroup, ProductGroupStats, ProductStats
from core.exceptions import AlreadyExistsError

DUPLICATE_NAME_MESSAGE = "Группа с таким названием уже существует"


class Purchase:
    def __init__(
        self,
        *,
        product_id: UUID,
        occurred_at: datetime,
        transaction_id: UUID,
        position_id: UUID,
        amount: Decimal,
        quantity: Decimal,
        unit: str | None,
        currency_code: str,
        visible: bool = True,
    ) -> None:
        self.product_id = product_id
        self.occurred_at = occurred_at
        self.transaction_id = transaction_id
        self.position_id = position_id
        self.amount = amount
        self.quantity = quantity
        self.unit = unit
        self.currency_code = currency_code
        self.visible = visible


class InMemoryProductCatalog:
    def __init__(self) -> None:
        self.products: dict[UUID, Product] = {}
        self.groups: dict[UUID, ProductGroup] = {}
        self.product_links: set[tuple[UUID, UUID]] = set()
        self.group_links: set[tuple[UUID, UUID]] = set()
        self.purchases: list[Purchase] = []

    def add_product(self, product: Product) -> Product:
        self.products[product.id] = product
        return product

    def add_group(self, group: ProductGroup) -> ProductGroup:
        self.groups[group.id] = group
        return group

    def stats(self, product: Product) -> ProductStats:
        visible = [item for item in self.purchases if item.product_id == product.id and item.visible]
        last = max(visible, key=lambda item: (item.occurred_at, item.transaction_id, item.position_id), default=None)
        return ProductStats(
            id=product.id,
            workspace_id=product.workspace_id,
            name=product.name,
            created_at=product.created_at,
            purchase_count=len(visible),
            last_purchase_date=None if last is None else last.occurred_at,
            last_amount=None if last is None else last.amount,
            last_quantity=None if last is None else last.quantity,
            last_unit=None if last is None else last.unit,
            last_currency_code=None if last is None else last.currency_code,
            group_count=sum(1 for group_id, product_id in self.product_links if product_id == product.id),
        )

    def group_stats(self, group: ProductGroup) -> ProductGroupStats:
        return ProductGroupStats(
            id=group.id,
            workspace_id=group.workspace_id,
            name=group.name,
            created_at=group.created_at,
            product_count=sum(1 for group_id, _ in self.product_links if group_id == group.id),
            group_count=sum(1 for parent_id, _ in self.group_links if parent_id == group.id),
            parent_count=sum(1 for _, child_id in self.group_links if child_id == group.id),
        )

    def descendants(self, group_ids: Sequence[UUID]) -> set[UUID]:
        found: set[UUID] = set()
        stack = list(group_ids)
        while stack:
            parent_id = stack.pop()
            for link_parent, child_id in self.group_links:
                if link_parent == parent_id and child_id not in found:
                    found.add(child_id)
                    stack.append(child_id)
        return found

    def reaches(self, group_ids: Sequence[UUID]) -> set[UUID]:
        return set(group_ids) | self.descendants(group_ids)


class InMemoryProductRepository:
    def __init__(self, catalog: InMemoryProductCatalog) -> None:
        self.catalog = catalog

    async def list_products(
        self,
        workspace_id: UUID,
        *,
        search: str | None,
        ungrouped: bool,
        group_id: UUID | None,
        limit: int | None,
        offset: int,
    ) -> tuple[list[ProductStats], int]:
        grouped = {product_id for _, product_id in self.catalog.product_links}
        needle = search.casefold() if search else None
        items = []
        for product in self.catalog.products.values():
            if product.workspace_id != workspace_id:
                continue
            if needle is not None and needle not in product.name.casefold():
                continue
            if ungrouped and product.id in grouped:
                continue
            if group_id is not None and (group_id, product.id) not in self.catalog.product_links:
                continue
            items.append(product)
        items.sort(key=lambda product: (product.created_at, product.id))
        total = len(items)
        page = items[offset:] if limit is None else items[offset : offset + limit]
        return [self.catalog.stats(product) for product in page], total

    async def get_stats(self, product_id: UUID, workspace_id: UUID) -> ProductStats | None:
        product = self.catalog.products.get(product_id)
        if product is None or product.workspace_id != workspace_id:
            return None
        return self.catalog.stats(product)

    async def list_groups(self, product_id: UUID, workspace_id: UUID) -> list[ProductGroup]:
        groups = [
            self.catalog.groups[group_id]
            for group_id, linked_product in self.catalog.product_links
            if linked_product == product_id and self.catalog.groups[group_id].workspace_id == workspace_id
        ]
        groups.sort(key=lambda group: (group.created_at, group.id))
        return groups


class InMemoryProductGroupRepository:
    def __init__(self, catalog: InMemoryProductCatalog) -> None:
        self.catalog = catalog

    async def lock_workspace(self, workspace_id: UUID) -> None:
        return None

    async def add(self, group: ProductGroup) -> ProductGroup:
        if any(
            item.workspace_id == group.workspace_id and item.name == group.name
            for item in self.catalog.groups.values()
        ):
            raise AlreadyExistsError(DUPLICATE_NAME_MESSAGE)
        self.catalog.groups[group.id] = group
        return group

    async def get_stats(self, group_id: UUID, workspace_id: UUID) -> ProductGroupStats | None:
        group = self.catalog.groups.get(group_id)
        if group is None or group.workspace_id != workspace_id:
            return None
        return self.catalog.group_stats(group)

    async def list_groups(
        self,
        workspace_id: UUID,
        *,
        search: str | None,
        root: bool,
        parent_id: UUID | None,
        limit: int | None,
        offset: int,
    ) -> tuple[list[ProductGroupStats], int]:
        children = {child_id for _, child_id in self.catalog.group_links}
        needle = search.casefold() if search else None
        items = []
        for group in self.catalog.groups.values():
            if group.workspace_id != workspace_id:
                continue
            if needle is not None and needle not in group.name.casefold():
                continue
            if root and group.id in children:
                continue
            if parent_id is not None and (parent_id, group.id) not in self.catalog.group_links:
                continue
            items.append(group)
        items.sort(key=lambda group: (group.created_at, group.id))
        total = len(items)
        page = items[offset:] if limit is None else items[offset : offset + limit]
        return [self.catalog.group_stats(group) for group in page], total

    async def list_parents(self, group_id: UUID, workspace_id: UUID) -> list[ProductGroup]:
        parents = [
            self.catalog.groups[parent_id]
            for parent_id, child_id in self.catalog.group_links
            if child_id == group_id and self.catalog.groups[parent_id].workspace_id == workspace_id
        ]
        parents.sort(key=lambda group: (group.created_at, group.id))
        return parents

    async def list_by_ids(self, workspace_id: UUID, group_ids: Sequence[UUID]) -> list[ProductGroup]:
        return [
            group
            for group_id in group_ids
            if (group := self.catalog.groups.get(group_id)) is not None and group.workspace_id == workspace_id
        ]

    async def list_product_ids(self, workspace_id: UUID, product_ids: Sequence[UUID]) -> set[UUID]:
        return {
            product_id
            for product_id in product_ids
            if (product := self.catalog.products.get(product_id)) is not None and product.workspace_id == workspace_id
        }

    async def rename(self, group_id: UUID, workspace_id: UUID, name: str) -> ProductGroup | None:
        group = self.catalog.groups.get(group_id)
        if group is None or group.workspace_id != workspace_id:
            return None
        if any(
            item.workspace_id == workspace_id and item.name == name and item.id != group_id
            for item in self.catalog.groups.values()
        ):
            raise AlreadyExistsError(DUPLICATE_NAME_MESSAGE)
        renamed = group.model_copy(update={"name": name})
        self.catalog.groups[group_id] = renamed
        return renamed

    async def delete(self, group_id: UUID, workspace_id: UUID) -> bool:
        group = self.catalog.groups.get(group_id)
        if group is None or group.workspace_id != workspace_id:
            return False
        del self.catalog.groups[group_id]
        self.catalog.group_links = {
            link for link in self.catalog.group_links if link[0] != group_id and link[1] != group_id
        }
        self.catalog.product_links = {link for link in self.catalog.product_links if link[0] != group_id}
        return True

    async def find_cycle_name(self, parent_ids: Sequence[UUID], group_ids: Sequence[UUID]) -> str | None:
        if not parent_ids or not group_ids:
            return None
        parents = set(parent_ids)
        for group_id in group_ids:
            group = self.catalog.groups.get(group_id)
            if group is not None and self.catalog.reaches([group_id]) & parents:
                return group.name
        return None

    async def list_product_ids_in_groups(self, workspace_id: UUID, group_ids: Sequence[UUID]) -> set[UUID]:
        tree_ids = self.catalog.reaches(group_ids)
        selected: set[UUID] = set()
        for group_id, product_id in self.catalog.product_links:
            product = self.catalog.products.get(product_id)
            if group_id in tree_ids and product is not None and product.workspace_id == workspace_id:
                selected.add(product_id)
        return selected

    async def list_descendant_ids(self, group_ids: Sequence[UUID]) -> set[UUID]:
        return self.catalog.descendants(group_ids)

    async def add_links(
        self, parent_ids: Sequence[UUID], product_ids: Sequence[UUID], group_ids: Sequence[UUID]
    ) -> None:
        for parent_id in parent_ids:
            for product_id in product_ids:
                self.catalog.product_links.add((parent_id, product_id))
            for group_id in group_ids:
                self.catalog.group_links.add((parent_id, group_id))

    async def remove_links(self, parent_id: UUID, product_ids: Sequence[UUID], group_ids: Sequence[UUID]) -> None:
        self.catalog.product_links -= {(parent_id, product_id) for product_id in product_ids}
        self.catalog.group_links -= {(parent_id, group_id) for group_id in group_ids}
