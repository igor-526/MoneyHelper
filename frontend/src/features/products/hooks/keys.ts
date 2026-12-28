export function productsQueryKey(workspaceId: string) {
  return ["products", workspaceId] as const;
}

export function productListKey(
  workspaceId: string,
  filter: { search?: string; ungrouped?: boolean; groupId?: string },
) {
  return [...productsQueryKey(workspaceId), "list", filter] as const;
}

export function productDetailKey(workspaceId: string, productId: string) {
  return [...productsQueryKey(workspaceId), "detail", productId] as const;
}

export function productGroupsQueryKey(workspaceId: string) {
  return ["product-groups", workspaceId] as const;
}

export function productGroupListKey(
  workspaceId: string,
  filter: { search?: string; root?: boolean; parentId?: string },
) {
  return [...productGroupsQueryKey(workspaceId), "list", filter] as const;
}

export function productGroupDetailKey(workspaceId: string, groupId: string) {
  return [...productGroupsQueryKey(workspaceId), "detail", groupId] as const;
}

export function forbiddenParentsKey(workspaceId: string, groupId: string) {
  return [...productGroupsQueryKey(workspaceId), "forbidden-parents", groupId] as const;
}

export function nextOffset(pages: { items: unknown[]; total: number }[]): number | undefined {
  const last = pages.at(-1);
  if (!last || last.items.length === 0) return undefined;
  const loaded = pages.reduce((sum, page) => sum + page.items.length, 0);
  return loaded < last.total ? loaded : undefined;
}
