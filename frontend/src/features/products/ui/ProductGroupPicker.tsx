import { Button, Checkbox, Flex, Input, Spin, Typography } from "antd";
import { useState } from "react";
import styles from "./ProductGroupPicker.module.css";
import { AdaptiveDialog } from "./AdaptiveDialog";
import { useDeferredSearch } from "@/features/products/hooks/useDeferredSearch";
import { useLoadMore } from "@/features/products/hooks/useLoadMore";
import { useCreateProductGroup } from "@/features/products/hooks/useProductMutations";
import {
  useForbiddenParents,
  useInfiniteProductGroups,
  useInfiniteProducts,
  useProductGroup,
} from "@/features/products/hooks/useProducts";
import { readRecentProductGroups } from "@/features/products/services/recentGroups";
import { useIsMobile } from "@/hooks/useIsMobile";
import { useToast } from "@/hooks/useToast";
import { resolveErrorMessage, toApiError } from "@/lib/errors";
import type { Product, ProductGroup } from "@/types/api/products";
import { Icon } from "@/ui";

export interface UnavailableItem {
  id: string;
  reason: string;
}

export interface ProductPickerSelection {
  productIds: string[];
  groupIds: string[];
  groups: { id: string; name: string }[];
}

export interface ProductGroupPickerProps {
  open: boolean;
  title: string;
  selectable: "groups" | "products-and-groups";
  unavailable?: UnavailableItem[];
  /** Текущая группа: она и её предки недоступны, потому что создадут цикл. */
  cycleParentId?: string;
  initialProductIds?: string[];
  initialGroupIds?: string[];
  allowCreateGroup?: boolean;
  allowEmpty?: boolean;
  onClose: () => void;
  onConfirm: (selection: ProductPickerSelection) => void;
}

export function ProductGroupPicker(props: ProductGroupPickerProps) {
  return (
    <AdaptiveDialog open={props.open} title={props.title} onClose={props.onClose} fullHeight>
      {props.open ? <PickerBody {...props} /> : null}
    </AdaptiveDialog>
  );
}

function PickerBody({
  title,
  selectable,
  unavailable = [],
  cycleParentId,
  initialProductIds = [],
  initialGroupIds = [],
  allowCreateGroup = true,
  allowEmpty = false,
  onConfirm,
}: ProductGroupPickerProps) {
  const isMobile = useIsMobile();
  const toast = useToast();
  const createGroup = useCreateProductGroup();
  const [search, setSearch] = useState("");
  const [path, setPath] = useState<string[]>([]);
  const [selectedProducts, setSelectedProducts] = useState(() => new Set(initialProductIds));
  const [selectedGroups, setSelectedGroups] = useState(() => new Set(initialGroupIds));
  const [createError, setCreateError] = useState<string | null>(null);
  const [storedNames, setStoredNames] = useState<ReadonlyMap<string, string>>(() => new Map());
  const deferred = useDeferredSearch(search).trim();
  const drilledId = !deferred && path.length > 0 ? path[path.length - 1] : undefined;
  const detail = useProductGroup(drilledId);
  const groupsQuery = useInfiniteProductGroups(
    deferred ? { search: deferred } : { root: true },
    !drilledId,
  );
  const productsQuery = useInfiniteProducts(
    { search: deferred },
    selectable === "products-and-groups" && Boolean(deferred),
  );
  const groups = drilledId
    ? (detail.data?.groups ?? [])
    : (groupsQuery.data?.pages.flatMap((page) => page.items) ?? []);
  const products =
    selectable === "products-and-groups"
      ? drilledId
        ? (detail.data?.products ?? [])
        : (productsQuery.data?.pages.flatMap((page) => page.items) ?? [])
      : [];
  const recent = !deferred && path.length === 0 ? readRecentProductGroups() : [];
  const loadGroups = useLoadMore(
    () => {
      if (groupsQuery.hasNextPage && !groupsQuery.isFetchingNextPage)
        void groupsQuery.fetchNextPage();
    },
    !drilledId && Boolean(groupsQuery.hasNextPage),
  );
  const loadProducts = useLoadMore(
    () => {
      if (productsQuery.hasNextPage && !productsQuery.isFetchingNextPage) {
        void productsQuery.fetchNextPage();
      }
    },
    !drilledId && Boolean(productsQuery.hasNextPage),
  );

  const knownNames = new Map(storedNames);
  for (const group of groups) knownNames.set(group.id, group.name);
  for (const item of recent) knownNames.set(item.id, item.name);
  if (detail.data) knownNames.set(detail.data.id, detail.data.name);

  const rememberName = (id: string, name: string) => {
    setStoredNames((current) => {
      if (current.get(id) === name) return current;
      const next = new Map(current);
      next.set(id, name);
      return next;
    });
  };
  const toggleGroup = (id: string, name: string) => {
    rememberName(id, name);
    setSelectedGroups((current) => toggleSet(current, id));
  };
  const toggleProduct = (id: string) => {
    setSelectedProducts((current) => toggleSet(current, id));
  };
  const openGroup = (id: string) => {
    rememberName(id, knownNames.get(id) ?? id);
    setSearch("");
    setPath((current) => (deferred ? [id] : [...current, id]));
  };
  const confirm = () => {
    onConfirm({
      productIds: [...selectedProducts],
      groupIds: [...selectedGroups],
      groups: [...selectedGroups].map((id) => ({ id, name: knownNames.get(id) ?? id })),
    });
  };
  const create = () => {
    const name = search.trim();
    if (!name) return;
    setCreateError(null);
    createGroup.mutate(
      { name },
      {
        onSuccess: (created) => {
          rememberName(created.id, created.name);
          setSelectedGroups((current) => new Set(current).add(created.id));
          setSearch("");
          toast.success("Группа создана");
        },
        onError: (error) => {
          const apiError = toApiError(error);
          const message = apiError.detail ?? resolveErrorMessage(apiError);
          if (apiError.kind === "conflict" || apiError.kind === "validation")
            setCreateError(message);
          toast.error(message);
        },
      },
    );
  };
  const trail = path.map((id) => knownNames.get(id) ?? "…");
  const loading = drilledId ? detail.isPending : groupsQuery.isPending;
  const count = selectedProducts.size + selectedGroups.size;

  return (
    <div className={isMobile ? `${styles.picker} ${styles.pickerMobile}` : styles.picker}>
      <Input
        allowClear
        aria-label="Поиск товаров и групп"
        placeholder="Поиск"
        value={search}
        onChange={(event) => {
          setSearch(event.target.value);
          setCreateError(null);
        }}
      />
      {allowCreateGroup && search.trim() ? (
        <Button className={styles.touch} block loading={createGroup.isPending} onClick={create}>
          Создать группу «{search.trim()}»
        </Button>
      ) : null}
      {createError ? <Typography.Text type="danger">{createError}</Typography.Text> : null}
      {path.length > 0 && !deferred ? (
        <Flex vertical gap={8}>
          <nav aria-label="Путь в выборе" className={styles.results}>
            <Button type="link" className={styles.touch} onClick={() => setPath([])}>
              Группы
            </Button>
            {path.map((id, index) =>
              index === path.length - 1 ? (
                <Typography.Text key={id} aria-current="page">
                  {trail[index]}
                </Typography.Text>
              ) : (
                <Button
                  key={id}
                  type="link"
                  className={styles.touch}
                  onClick={() => setPath(path.slice(0, index + 1))}
                >
                  {trail[index]}
                </Button>
              ),
            )}
          </nav>
          <Button className={styles.touch} onClick={() => setPath(path.slice(0, -1))}>
            Назад
          </Button>
        </Flex>
      ) : null}
      <div className={styles.results} aria-label={title}>
        {recent.length > 0 ? (
          <section aria-label="Недавние">
            <Typography.Text strong>Недавние</Typography.Text>
            {recent.map((item) => (
              <GroupOption
                key={`recent-${item.id}`}
                group={{
                  id: item.id,
                  name: item.name,
                  product_count: 0,
                  group_count: 0,
                  parent_count: 0,
                }}
                selected={selectedGroups.has(item.id)}
                showPath={false}
                unavailable={unavailable}
                cycleParentId={cycleParentId}
                onToggle={() => toggleGroup(item.id, item.name)}
                onOpen={() => openGroup(item.id)}
              />
            ))}
          </section>
        ) : null}
        {loading ? <Spin /> : null}
        {groups.map((group) => (
          <GroupOption
            key={group.id}
            group={group}
            selected={selectedGroups.has(group.id)}
            showPath={Boolean(deferred)}
            unavailable={unavailable}
            cycleParentId={cycleParentId}
            onToggle={() => toggleGroup(group.id, group.name)}
            onOpen={() => openGroup(group.id)}
          />
        ))}
        <div ref={loadGroups} />
        {products.map((product) => (
          <ProductOption
            key={product.id}
            product={product}
            selected={selectedProducts.has(product.id)}
            unavailable={unavailable}
            onToggle={() => toggleProduct(product.id)}
          />
        ))}
        <div ref={loadProducts} />
        {!loading && groups.length === 0 && products.length === 0 && recent.length === 0 ? (
          <Typography.Text type="secondary">Ничего не найдено</Typography.Text>
        ) : null}
      </div>
      <div className={styles.confirm}>
        <Typography.Text role="status">Выбрано: {count}</Typography.Text>
        <Button
          type="primary"
          block
          className={styles.touch}
          disabled={count === 0 && !allowEmpty}
          onClick={confirm}
        >
          Готово
        </Button>
      </div>
    </div>
  );
}

function toggleSet(current: Set<string>, id: string) {
  const next = new Set(current);
  if (next.has(id)) next.delete(id);
  else next.add(id);
  return next;
}

function GroupOption({
  group,
  selected,
  showPath,
  unavailable,
  cycleParentId,
  onToggle,
  onOpen,
}: {
  group: ProductGroup;
  selected: boolean;
  showPath: boolean;
  unavailable: UnavailableItem[];
  cycleParentId?: string;
  onToggle: () => void;
  onOpen: () => void;
}) {
  const forbidden = useForbiddenParents(cycleParentId ? group.id : undefined);
  const parents = useProductGroup(showPath ? group.id : undefined);
  const listed = unavailable.find((item) => item.id === group.id);
  const isCurrent = cycleParentId !== undefined && group.id === cycleParentId;
  const createsCycle =
    cycleParentId !== undefined &&
    (forbidden.isPending ||
      forbidden.isError ||
      (forbidden.data?.ids.includes(cycleParentId) ?? false));
  const reason =
    listed?.reason ??
    (isCurrent
      ? "Текущая группа"
      : createsCycle
        ? forbidden.isPending
          ? "Проверка связей"
          : "Создаст цикл"
        : undefined);
  const pathText = !showPath
    ? null
    : parents.data
      ? parents.data.parents.map((parent) => parent.name).join(" › ") || "Корневая группа"
      : "…";

  return (
    <Flex align="flex-start" gap={8} style={{ minWidth: 0 }}>
      <Checkbox
        className={styles.touch}
        aria-label={`Выбрать «${group.name}»`}
        checked={selected}
        disabled={Boolean(reason)}
        onChange={onToggle}
      />
      <Flex vertical style={{ minWidth: 0, flex: 1 }}>
        <Flex align="center" gap={8} style={{ minWidth: 0 }}>
          <Icon name="folder-input" label="Группа" />
          <Typography.Text style={{ overflowWrap: "anywhere" }}>{group.name}</Typography.Text>
        </Flex>
        {pathText ? (
          <Typography.Text type="secondary" className={styles.path}>
            {pathText}
          </Typography.Text>
        ) : null}
        {reason ? <Typography.Text type="secondary">{reason}</Typography.Text> : null}
      </Flex>
      <Button
        type="text"
        className={styles.touch}
        aria-label={`Открыть группу ${group.name}`}
        onClick={onOpen}
      >
        Открыть
      </Button>
    </Flex>
  );
}

function ProductOption({
  product,
  selected,
  unavailable,
  onToggle,
}: {
  product: Product;
  selected: boolean;
  unavailable: UnavailableItem[];
  onToggle: () => void;
}) {
  const reason = unavailable.find((item) => item.id === product.id)?.reason;
  return (
    <Flex align="center" gap={8} style={{ minWidth: 0 }}>
      <Checkbox
        className={styles.touch}
        aria-label={`Выбрать «${product.name}»`}
        checked={selected}
        disabled={Boolean(reason)}
        onChange={onToggle}
      />
      <Flex vertical style={{ minWidth: 0 }}>
        <Typography.Text style={{ overflowWrap: "anywhere" }}>{product.name}</Typography.Text>
        {reason ? <Typography.Text type="secondary">{reason}</Typography.Text> : null}
      </Flex>
    </Flex>
  );
}
