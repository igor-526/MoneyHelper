import { Button, Flex, Input, Spin, Typography, theme } from "antd";
import { useState, type ReactNode } from "react";
import { useSearchParams } from "react-router-dom";
import styles from "./ProductsPage.module.css";
import { parseProductsLocation, productsSearch, type ProductsTab } from "./productsUrl";
import { useDeferredSearch } from "@/features/products/hooks/useDeferredSearch";
import { useLoadMore } from "@/features/products/hooks/useLoadMore";
import {
  useAddProductGroupLinks,
  useDeleteProductGroupLinks,
} from "@/features/products/hooks/useProductMutations";
import {
  useForbiddenParentIds,
  useGroupTrail,
  useInfiniteProductGroups,
  useInfiniteProducts,
} from "@/features/products/hooks/useProducts";
import { rememberRecentProductGroups } from "@/features/products/services/recentGroups";
import { formatUnitPrice, groupSummary, purchaseLabel } from "@/features/products/ui/productText";
import { CatalogCard, CatalogMeta, ItemMenu } from "@/features/products/ui/CatalogCard";
import { DeleteGroupDialog } from "@/features/products/ui/DeleteGroupDialog";
import { GroupNameDialog, type GroupNameRequest } from "@/features/products/ui/GroupNameDialog";
import {
  ProductGroupPicker,
  type ProductPickerSelection,
} from "@/features/products/ui/ProductGroupPicker";
import { useIsMobile } from "@/hooks/useIsMobile";
import { useToast } from "@/hooks/useToast";
import type { Product, ProductGroup } from "@/types/api/products";
import { EmptyState, PageTabs } from "@/ui";

type ItemKind = "product" | "group";

interface SelectedItem {
  kind: ItemKind;
  id: string;
  name: string;
}

type PickerRequest =
  { kind: "parents"; productIds: string[]; groupIds: string[] } | { kind: "children" };

const TABS = [
  { value: "ungrouped" as const, label: "Без группы" },
  { value: "groups" as const, label: "Группы" },
];

const REMOVE_AND_ADD = [
  { key: "remove", label: "Убрать из группы" },
  { key: "add", label: "Добавить ещё в группу" },
];

const SUBGROUP_MENU = [
  ...REMOVE_AND_ADD,
  { key: "rename", label: "Переименовать" },
  { key: "delete", label: "Удалить", danger: true as const },
];

function itemKey(item: SelectedItem) {
  return `${item.kind}:${item.id}`;
}

export function ProductsPage() {
  const { token } = theme.useToken();
  const isMobile = useIsMobile();
  const toast = useToast();
  const [searchParams, setSearchParams] = useSearchParams();
  const { tab, path } = parseProductsLocation(searchParams);
  const [search, setSearch] = useState("");
  const deferredSearch = useDeferredSearch(search).trim();
  const [selected, setSelected] = useState<Map<string, SelectedItem>>(() => new Map());
  const [mobileSelection, setMobileSelection] = useState(false);
  const [picker, setPicker] = useState<PickerRequest | null>(null);
  const [nameRequest, setNameRequest] = useState<GroupNameRequest | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<ProductGroup | null>(null);
  const locationKey = `${tab}:${path.join(",")}`;
  const [seenLocation, setSeenLocation] = useState(locationKey);
  if (seenLocation !== locationKey) {
    setSeenLocation(locationKey);
    setSelected(new Map());
    setMobileSelection(false);
  }

  const trailQueries = useGroupTrail(tab === "groups" ? path : []);
  const current = path.length > 0 ? trailQueries[path.length - 1]?.data : undefined;
  const trailPending = path.length > 0 && trailQueries.some((query) => query.isPending);
  const productsQuery = useInfiniteProducts(
    { search: deferredSearch || undefined, ungrouped: true },
    tab === "ungrouped",
  );
  const rootGroupsQuery = useInfiniteProductGroups(
    deferredSearch ? { search: deferredSearch } : { root: true },
    tab === "groups" && path.length === 0,
  );
  const addLinks = useAddProductGroupLinks();
  const removeLinks = useDeleteProductGroupLinks();
  const subjectGroupIds = picker?.kind === "parents" ? picker.groupIds : [];
  const forbiddenQueries = useForbiddenParentIds(subjectGroupIds, picker?.kind === "parents");
  const unavailable = [
    ...new Set([...subjectGroupIds, ...forbiddenQueries.flatMap((query) => query.data?.ids ?? [])]),
  ].map((id) => ({ id, reason: "Создаст цикл" }));

  const products = productsQuery.data?.pages.flatMap((page) => page.items) ?? [];
  const rootGroups = rootGroupsQuery.data?.pages.flatMap((page) => page.items) ?? [];
  const needle = search.trim().toLowerCase();
  const subgroups = (current?.groups ?? []).filter((group) =>
    group.name.toLowerCase().includes(needle),
  );
  const groupProducts = (current?.products ?? []).filter((product) =>
    product.name.toLowerCase().includes(needle),
  );
  const selectionMode = isMobile && mobileSelection;
  const showCheckbox = !isMobile || mobileSelection;
  const showActions = mobileSelection || selected.size > 0;
  const picked = [...selected.values()];
  const pickedProducts = picked.filter((item) => item.kind === "product").map((item) => item.id);
  const pickedGroups = picked.filter((item) => item.kind === "group").map((item) => item.id);

  const go = (nextTab: ProductsTab, nextPath: string[]) => {
    setSearchParams(productsSearch(nextTab, nextPath));
  };
  const clearSelection = () => {
    setSelected(new Map());
    setMobileSelection(false);
  };
  const toggle = (item: SelectedItem) => {
    setSelected((currentSelection) => {
      const next = new Map(currentSelection);
      const key = itemKey(item);
      if (next.has(key)) next.delete(key);
      else next.set(key, item);
      return next;
    });
  };
  const hold = (item: SelectedItem) => {
    setMobileSelection(true);
    setSelected((currentSelection) => new Map(currentSelection).set(itemKey(item), item));
  };
  const isSelected = (kind: ItemKind, id: string) => selected.has(`${kind}:${id}`);
  const loadProducts = useLoadMore(
    () => {
      if (productsQuery.hasNextPage && !productsQuery.isFetchingNextPage) {
        void productsQuery.fetchNextPage();
      }
    },
    tab === "ungrouped" && Boolean(productsQuery.hasNextPage),
  );
  const loadGroups = useLoadMore(
    () => {
      if (rootGroupsQuery.hasNextPage && !rootGroupsQuery.isFetchingNextPage) {
        void rootGroupsQuery.fetchNextPage();
      }
    },
    tab === "groups" && path.length === 0 && Boolean(rootGroupsQuery.hasNextPage),
  );

  const confirmPicker = (selection: ProductPickerSelection) => {
    if (!picker) return;
    const parentIds = picker.kind === "parents" ? selection.groupIds : path.slice(-1);
    const productIds = picker.kind === "parents" ? picker.productIds : selection.productIds;
    const groupIds = picker.kind === "parents" ? picker.groupIds : selection.groupIds;
    const remembered =
      picker.kind === "parents"
        ? selection.groups
        : current
          ? [{ id: current.id, name: current.name }]
          : [];
    const names =
      picker.kind === "parents"
        ? selection.groups.map((group) => group.name)
        : current
          ? [current.name]
          : [];
    setPicker(null);
    addLinks.mutate(
      { parent_ids: parentIds, product_ids: productIds, group_ids: groupIds },
      {
        onSuccess: () => {
          rememberRecentProductGroups(remembered);
          clearSelection();
          toast.success(`Добавлено в группы: ${names.join(", ")}`);
        },
      },
    );
  };

  const removeFromCurrent = (productIds: string[], groupIds: string[]) => {
    const parentId = path.at(-1);
    if (!parentId) return;
    removeLinks.mutate(
      { parent_id: parentId, product_ids: productIds, group_ids: groupIds },
      {
        onSuccess: () => {
          clearSelection();
          toast.success("Убрано из группы");
        },
      },
    );
  };

  const onItemAction = (item: SelectedItem, group: ProductGroup | undefined, key: string) => {
    if (key === "remove") {
      removeFromCurrent(
        item.kind === "product" ? [item.id] : [],
        item.kind === "group" ? [item.id] : [],
      );
    } else if (key === "add") {
      setPicker({
        kind: "parents",
        productIds: item.kind === "product" ? [item.id] : [],
        groupIds: item.kind === "group" ? [item.id] : [],
      });
    } else if (key === "rename" && group) {
      setNameRequest({ kind: "rename", id: group.id, name: group.name });
    } else if (key === "delete" && group) {
      setDeleteTarget(group);
    }
  };

  const alsoParents =
    current && current.parent_count > 1
      ? current.parents.filter((parent) => parent.id !== path.at(-2))
      : [];

  return (
    <Flex vertical gap={16} className={styles.page} data-testid="products-page">
      <Typography.Title level={3} style={{ margin: 0 }}>
        Товары
      </Typography.Title>
      <PageTabs
        ariaLabel="Раздел товаров"
        options={TABS}
        value={tab}
        onChange={(value) => {
          setSearch("");
          go(value, []);
        }}
      />
      <Input
        allowClear
        aria-label={tab === "groups" ? "Поиск групп" : "Поиск товаров"}
        placeholder="Поиск"
        value={search}
        onChange={(event) => setSearch(event.target.value)}
      />
      {showActions ? (
        <Flex gap={8} align="center" wrap>
          <Typography.Text role="status">Выбрано: {selected.size}</Typography.Text>
          <Button className={styles.touch} onClick={clearSelection}>
            Отмена
          </Button>
        </Flex>
      ) : null}
      {tab === "ungrouped" ? (
        productsQuery.isPending ? (
          <Spin />
        ) : productsQuery.isError ? null : products.length === 0 ? (
          <EmptyState
            icon="shopping-bag"
            title={deferredSearch ? "Ничего не найдено" : "Все товары разложены по группам"}
          />
        ) : (
          products.map((product) => (
            <ProductRow
              key={product.id}
              product={product}
              selected={isSelected("product", product.id)}
              showCheckbox={showCheckbox}
              selectionMode={selectionMode}
              onToggle={() => toggle({ kind: "product", id: product.id, name: product.name })}
              onHold={
                isMobile && !mobileSelection
                  ? () => hold({ kind: "product", id: product.id, name: product.name })
                  : undefined
              }
            />
          ))
        )
      ) : trailPending ? (
        <Spin />
      ) : path.length === 0 ? (
        <>
          <Button
            type="primary"
            className={styles.touch}
            block={isMobile}
            onClick={() => setNameRequest({ kind: "create", parentIds: [] })}
            style={{ alignSelf: "flex-start" }}
          >
            Создать группу
          </Button>
          {rootGroupsQuery.isPending ? (
            <Spin />
          ) : rootGroupsQuery.isError ? null : rootGroups.length === 0 ? (
            <EmptyState
              icon="folder-input"
              title={deferredSearch ? "Ничего не найдено" : "Групп пока нет"}
            />
          ) : (
            rootGroups.map((group) => (
              <GroupRow
                key={group.id}
                group={group}
                selected={isSelected("group", group.id)}
                showCheckbox={showCheckbox}
                selectionMode={selectionMode}
                onOpen={() => go("groups", [group.id])}
                onToggle={() => toggle({ kind: "group", id: group.id, name: group.name })}
                onHold={
                  isMobile && !mobileSelection
                    ? () => hold({ kind: "group", id: group.id, name: group.name })
                    : undefined
                }
              />
            ))
          )}
        </>
      ) : current ? (
        <>
          <nav aria-label="Путь группы" className={styles.crumbs}>
            <Button type="link" className={styles.touch} onClick={() => go("groups", [])}>
              Группы
            </Button>
            {path.map((id, index) => {
              const name = trailQueries[index]?.data?.name ?? "…";
              return index === path.length - 1 ? (
                <Typography.Text key={id} aria-current="page" style={{ overflowWrap: "anywhere" }}>
                  {name}
                </Typography.Text>
              ) : (
                <Button
                  key={id}
                  type="link"
                  className={styles.touch}
                  onClick={() => go("groups", path.slice(0, index + 1))}
                >
                  {name}
                </Button>
              );
            })}
          </nav>
          <Flex gap={8} wrap align="center">
            <Button className={styles.touch} onClick={() => go("groups", path.slice(0, -1))}>
              Назад
            </Button>
            <Typography.Title level={4} style={{ margin: 0, overflowWrap: "anywhere" }}>
              {current.name}
            </Typography.Title>
            <ItemMenu
              label="Действия с группой"
              items={[
                { key: "rename", label: "Переименовать" },
                { key: "add", label: "Добавить ещё в группу" },
                { key: "delete", label: "Удалить", danger: true },
              ]}
              onAction={(key) => {
                if (key === "rename") {
                  setNameRequest({ kind: "rename", id: current.id, name: current.name });
                } else if (key === "add") {
                  setPicker({ kind: "parents", productIds: [], groupIds: [current.id] });
                } else if (key === "delete") {
                  setDeleteTarget(current);
                }
              }}
            />
          </Flex>
          {alsoParents.length > 0 ? (
            <Flex wrap gap={8} align="center">
              <Typography.Text>Входит также в:</Typography.Text>
              {alsoParents.map((parent) => (
                <Button
                  key={parent.id}
                  type="link"
                  className={styles.touch}
                  onClick={() => go("groups", [parent.id])}
                >
                  {parent.name}
                </Button>
              ))}
            </Flex>
          ) : null}
          <Flex gap={8} wrap>
            <Button
              className={styles.touch}
              onClick={() => setNameRequest({ kind: "create", parentIds: [current.id] })}
            >
              Создать группу
            </Button>
            <Button className={styles.touch} onClick={() => setPicker({ kind: "children" })}>
              Добавить
            </Button>
          </Flex>
          {subgroups.map((group) => (
            <GroupRow
              key={group.id}
              group={group}
              selected={isSelected("group", group.id)}
              showCheckbox={showCheckbox}
              selectionMode={selectionMode}
              onOpen={() => go("groups", [...path, group.id])}
              onToggle={() => toggle({ kind: "group", id: group.id, name: group.name })}
              onHold={
                isMobile && !mobileSelection
                  ? () => hold({ kind: "group", id: group.id, name: group.name })
                  : undefined
              }
              menu={
                <ItemMenu
                  label={`Действия: ${group.name}`}
                  items={SUBGROUP_MENU}
                  onAction={(key) =>
                    onItemAction({ kind: "group", id: group.id, name: group.name }, group, key)
                  }
                />
              }
            />
          ))}
          {groupProducts.map((product) => (
            <ProductRow
              key={product.id}
              product={product}
              selected={isSelected("product", product.id)}
              showCheckbox={showCheckbox}
              selectionMode={selectionMode}
              onToggle={() => toggle({ kind: "product", id: product.id, name: product.name })}
              onHold={
                isMobile && !mobileSelection
                  ? () => hold({ kind: "product", id: product.id, name: product.name })
                  : undefined
              }
              menu={
                <ItemMenu
                  label={`Действия: ${product.name}`}
                  items={REMOVE_AND_ADD}
                  onAction={(key) =>
                    onItemAction(
                      { kind: "product", id: product.id, name: product.name },
                      undefined,
                      key,
                    )
                  }
                />
              }
            />
          ))}
          {!needle && subgroups.length === 0 && groupProducts.length === 0 ? (
            <EmptyState icon="folder-input" title="В группе пока ничего нет" />
          ) : null}
          {needle && subgroups.length === 0 && groupProducts.length === 0 ? (
            <EmptyState icon="folder-input" title="Ничего не найдено" />
          ) : null}
        </>
      ) : (
        <EmptyState
          icon="folder-input"
          title="Группа не найдена"
          action={{ label: "К группам", onClick: () => go("groups", []) }}
        />
      )}
      <div ref={tab === "ungrouped" ? loadProducts : loadGroups} />
      {showActions ? (
        <div
          className={`${styles.actions} ${isMobile ? styles.actionsMobile : styles.actionsDesktop}`}
          style={{ background: token.colorBgLayout }}
        >
          <Button
            type="primary"
            block
            className={styles.touch}
            disabled={selected.size === 0 || addLinks.isPending}
            onClick={() =>
              setPicker({ kind: "parents", productIds: pickedProducts, groupIds: pickedGroups })
            }
          >
            В группу ({selected.size})
          </Button>
          {tab === "groups" && path.length > 0 ? (
            <Button
              block
              className={styles.touch}
              disabled={selected.size === 0 || removeLinks.isPending}
              onClick={() => removeFromCurrent(pickedProducts, pickedGroups)}
            >
              Убрать из группы
            </Button>
          ) : null}
        </div>
      ) : null}
      <ProductGroupPicker
        open={picker !== null}
        title={picker?.kind === "children" ? "Добавить в группу" : "В группу"}
        selectable={picker?.kind === "children" ? "products-and-groups" : "groups"}
        unavailable={picker?.kind === "parents" ? unavailable : undefined}
        cycleParentId={picker?.kind === "children" ? path.at(-1) : undefined}
        onClose={() => setPicker(null)}
        onConfirm={confirmPicker}
      />
      <GroupNameDialog request={nameRequest} onClose={() => setNameRequest(null)} />
      <DeleteGroupDialog
        group={deleteTarget}
        onClose={() => setDeleteTarget(null)}
        onDeleted={() => {
          const removedId = deleteTarget?.id;
          setDeleteTarget(null);
          if (removedId && path.at(-1) === removedId) go("groups", path.slice(0, -1));
        }}
      />
    </Flex>
  );
}

function ProductRow({
  product,
  selected,
  showCheckbox,
  selectionMode,
  onToggle,
  onHold,
  menu,
}: {
  product: Product;
  selected: boolean;
  showCheckbox: boolean;
  selectionMode: boolean;
  onToggle: () => void;
  onHold?: () => void;
  menu?: ReactNode;
}) {
  const price = formatUnitPrice(product);
  return (
    <CatalogCard
      title={product.name}
      selected={selected}
      showCheckbox={showCheckbox}
      selectionMode={selectionMode}
      onToggle={onToggle}
      onHold={onHold}
      menu={menu}
      meta={
        <CatalogMeta>
          {purchaseLabel(product.purchase_count)}
          {price ? ` · ${price}` : ""}
        </CatalogMeta>
      }
    />
  );
}

function GroupRow({
  group,
  selected,
  showCheckbox,
  selectionMode,
  onOpen,
  onToggle,
  onHold,
  menu,
}: {
  group: ProductGroup;
  selected: boolean;
  showCheckbox: boolean;
  selectionMode: boolean;
  onOpen: () => void;
  onToggle: () => void;
  onHold?: () => void;
  menu?: ReactNode;
}) {
  return (
    <CatalogCard
      title={group.name}
      meta={<CatalogMeta>{groupSummary(group)}</CatalogMeta>}
      selected={selected}
      showCheckbox={showCheckbox}
      selectionMode={selectionMode}
      onOpen={onOpen}
      onToggle={onToggle}
      onHold={onHold}
      menu={menu}
    />
  );
}
