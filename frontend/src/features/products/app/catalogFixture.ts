import { ApiError } from "@/api";
import type { ApiRequest } from "@/types/ApiClient";

export interface CatalogProduct {
  id: string;
  name: string;
  purchase_count: number;
  last_purchase_date: string | null;
  last_amount: string | null;
  last_quantity: string | null;
  last_unit: string | null;
  last_currency_code: string | null;
}

export interface CatalogGroup {
  id: string;
  name: string;
}

export interface CatalogOptions {
  products?: (Partial<CatalogProduct> & Pick<CatalogProduct, "id" | "name">)[];
  groups?: CatalogGroup[];
  productLinks?: [string, string][];
  groupLinks?: [string, string][];
  linksError?: { status: 409 | 404; detail: string };
  deleteError?: { status: 404; detail: string };
}

const EMPTY_PRODUCT = {
  purchase_count: 0,
  last_purchase_date: null,
  last_amount: null,
  last_quantity: null,
  last_unit: null,
  last_currency_code: null,
};

/** Память каталога для тестов страницы и окна выбора. Не используется приложением. */
export function createCatalog(workspaceId: string, options: CatalogOptions = {}) {
  const products: CatalogProduct[] = (options.products ?? []).map((product) => ({
    ...EMPTY_PRODUCT,
    ...product,
  }));
  const groups = [...(options.groups ?? [])];
  const productLinks = new Map<string, Set<string>>();
  const groupLinks = new Map<string, Set<string>>();
  for (const [groupId, productId] of options.productLinks ?? []) {
    const set = productLinks.get(groupId) ?? new Set<string>();
    set.add(productId);
    productLinks.set(groupId, set);
  }
  for (const [parentId, childId] of options.groupLinks ?? []) {
    const set = groupLinks.get(parentId) ?? new Set<string>();
    set.add(childId);
    groupLinks.set(parentId, set);
  }

  const parentsOf = (id: string) =>
    [...groupLinks.entries()].filter(([, children]) => children.has(id)).map(([parent]) => parent);

  const descendantsOf = (id: string, acc = new Set<string>()): Set<string> => {
    for (const child of groupLinks.get(id) ?? []) {
      if (!acc.has(child)) {
        acc.add(child);
        descendantsOf(child, acc);
      }
    }
    return acc;
  };

  const groupView = (id: string) => {
    const group = groups.find((item) => item.id === id);
    if (!group) return undefined;
    return {
      ...group,
      product_count: productLinks.get(id)?.size ?? 0,
      group_count: groupLinks.get(id)?.size ?? 0,
      parent_count: parentsOf(id).length,
    };
  };

  const productView = (product: CatalogProduct) => ({
    ...product,
    group_count: [...productLinks.values()].filter((ids) => ids.has(product.id)).length,
  });

  const pageOf = (items: unknown[], query: ApiRequest["query"]) => {
    const offset = Number(query?.offset ?? 0);
    const limit = Number(query?.limit ?? 20);
    return { items: items.slice(offset, offset + limit), total: items.length, limit, offset };
  };

  return (request: ApiRequest) => {
    const { path, method, query } = request;
    const body = request.body as {
      name?: string;
      parent_ids?: string[];
      parent_id?: string;
      product_ids?: string[];
      group_ids?: string[];
    };
    const base = `/api/workspaces/${workspaceId}`;
    if (!path.startsWith(base)) throw new Error(`unexpected ${method} ${path}`);
    const rest = path.slice(base.length);

    if (method === "GET" && rest === "/products") {
      let items = products.map(productView);
      if (query?.ungrouped) items = items.filter((item) => item.group_count === 0);
      if (typeof query?.group_id === "string") {
        const ids = productLinks.get(query.group_id) ?? new Set<string>();
        items = items.filter((item) => ids.has(item.id));
      }
      if (typeof query?.search === "string" && query.search) {
        const needle = query.search.toLowerCase();
        items = items.filter((item) => item.name.toLowerCase().includes(needle));
      }
      return pageOf(items, query);
    }

    if (method === "GET" && rest === "/product-groups") {
      let items = groups.flatMap((group) => {
        const view = groupView(group.id);
        return view ? [view] : [];
      });
      if (query?.root) items = items.filter((item) => item.parent_count === 0);
      if (typeof query?.parent_id === "string") {
        const ids = groupLinks.get(query.parent_id) ?? new Set<string>();
        items = items.filter((item) => ids.has(item.id));
      }
      if (typeof query?.search === "string" && query.search) {
        const needle = query.search.toLowerCase();
        items = items.filter((item) => item.name.toLowerCase().includes(needle));
      }
      return pageOf(items, query);
    }

    const forbidden = rest.match(/^\/product-groups\/([^/]+)\/forbidden-parents$/);
    if (method === "GET" && forbidden) {
      const id = forbidden[1] ?? "";
      if (!groupView(id)) {
        throw new ApiError({ kind: "not_found", status: 404, detail: "Группа не найдена" });
      }
      return { ids: [id, ...descendantsOf(id)] };
    }

    const oneProduct = rest.match(/^\/products\/([^/]+)$/);
    if (method === "GET" && oneProduct) {
      const product = products.find((item) => item.id === oneProduct[1]);
      if (!product) {
        throw new ApiError({ kind: "not_found", status: 404, detail: "Товар не найден" });
      }
      return {
        ...productView(product),
        groups: [...productLinks.entries()]
          .filter(([, ids]) => ids.has(product.id))
          .map(([groupId]) => ({
            id: groupId,
            name: groups.find((group) => group.id === groupId)?.name ?? groupId,
          })),
      };
    }

    const one = rest.match(/^\/product-groups\/([^/]+)$/);
    if (one) {
      const id = one[1] ?? "";
      if (method === "GET") {
        const view = groupView(id);
        if (!view) {
          throw new ApiError({ kind: "not_found", status: 404, detail: "Группа не найдена" });
        }
        return {
          ...view,
          parents: parentsOf(id).map((parentId) => ({
            id: parentId,
            name: groups.find((group) => group.id === parentId)?.name ?? parentId,
          })),
          groups: [...(groupLinks.get(id) ?? [])].flatMap((childId) => {
            const child = groupView(childId);
            return child ? [child] : [];
          }),
          products: products
            .filter((product) => productLinks.get(id)?.has(product.id))
            .map(productView),
        };
      }
      if (method === "PATCH") {
        const group = groups.find((item) => item.id === id);
        if (!group) {
          throw new ApiError({ kind: "not_found", status: 404, detail: "Группа не найдена" });
        }
        if (groups.some((item) => item.name === body.name && item.id !== id)) {
          throw new ApiError({
            kind: "conflict",
            status: 409,
            detail: "Группа с таким названием уже существует",
          });
        }
        group.name = body.name ?? group.name;
        return groupView(id);
      }
      if (method === "DELETE") {
        const index = groups.findIndex((group) => group.id === id);
        if (index < 0) {
          throw new ApiError({ kind: "not_found", status: 404, detail: "Группа не найдена" });
        }
        groups.splice(index, 1);
        productLinks.delete(id);
        groupLinks.delete(id);
        for (const children of groupLinks.values()) children.delete(id);
        return undefined;
      }
    }

    if (method === "POST" && rest === "/product-groups") {
      const name = body.name ?? "";
      if (groups.some((group) => group.name === name)) {
        throw new ApiError({
          kind: "conflict",
          status: 409,
          detail: "Группа с таким названием уже существует",
        });
      }
      const id = `created-${groups.length + 1}`;
      groups.push({ id, name });
      for (const parentId of body.parent_ids ?? []) {
        const set = groupLinks.get(parentId) ?? new Set<string>();
        set.add(id);
        groupLinks.set(parentId, set);
      }
      return groupView(id);
    }

    if (method === "POST" && rest === "/product-groups/links") {
      if (options.linksError) {
        throw new ApiError({
          kind: options.linksError.status === 409 ? "conflict" : "not_found",
          status: options.linksError.status,
          detail: options.linksError.detail,
        });
      }
      const parentIds = body.parent_ids ?? [];
      const productIds = body.product_ids ?? [];
      const groupIds = body.group_ids ?? [];
      for (const groupId of groupIds) {
        const blocked = descendantsOf(groupId);
        blocked.add(groupId);
        for (const parentId of parentIds) {
          if (blocked.has(parentId)) {
            const name = groups.find((group) => group.id === parentId)?.name ?? parentId;
            throw new ApiError({
              kind: "conflict",
              status: 409,
              detail: `Нельзя добавить группу «${name}» саму в себя`,
            });
          }
        }
      }
      for (const parentId of parentIds) {
        if (!groupView(parentId)) {
          throw new ApiError({ kind: "not_found", status: 404, detail: "Группа не найдена" });
        }
        for (const productId of productIds) {
          if (!products.some((product) => product.id === productId)) {
            throw new ApiError({ kind: "not_found", status: 404, detail: "Товар не найден" });
          }
          const set = productLinks.get(parentId) ?? new Set<string>();
          set.add(productId);
          productLinks.set(parentId, set);
        }
        for (const groupId of groupIds) {
          const set = groupLinks.get(parentId) ?? new Set<string>();
          set.add(groupId);
          groupLinks.set(parentId, set);
        }
      }
      return undefined;
    }

    if (method === "POST" && rest === "/product-groups/links/delete") {
      if (options.deleteError) {
        throw new ApiError({
          kind: "not_found",
          status: options.deleteError.status,
          detail: options.deleteError.detail,
        });
      }
      const parentId = body.parent_id ?? "";
      for (const productId of body.product_ids ?? []) productLinks.get(parentId)?.delete(productId);
      for (const groupId of body.group_ids ?? []) groupLinks.get(parentId)?.delete(groupId);
      return undefined;
    }

    throw new Error(`unexpected ${method} ${path}`);
  };
}
