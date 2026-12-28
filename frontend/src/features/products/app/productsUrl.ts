export type ProductsTab = "ungrouped" | "groups";

export function parseProductsLocation(params: URLSearchParams): {
  tab: ProductsTab;
  path: string[];
} {
  const tab = params.get("tab") === "groups" ? "groups" : "ungrouped";
  const path =
    tab === "groups"
      ? (params.get("path") ?? "")
          .split(",")
          .map((id) => id.trim())
          .filter((id) => id.length > 0)
      : [];
  return { tab, path };
}

export function productsSearch(tab: ProductsTab, path: string[]): Record<string, string> {
  const search: Record<string, string> = { tab };
  if (tab === "groups" && path.length > 0) search.path = path.join(",");
  return search;
}
