import { useQuery } from "@tanstack/react-query";
import { useApiClient } from "@/shared/api";
import type { Page } from "@/shared/api";
import { useCurrentWorkspaceId } from "@/features/workspaces/WorkspaceContext";
import type { Category, CategoryType } from "./Category";

export function categoriesQueryKey(workspaceId: string) {
  return ["categories", workspaceId] as const;
}

export function categoryListKey(workspaceId: string, type: CategoryType | undefined) {
  return [...categoriesQueryKey(workspaceId), type ?? "all"] as const;
}

export function useCategories(type: CategoryType | undefined, enabled = true) {
  const api = useApiClient();
  const workspaceId = useCurrentWorkspaceId();
  return useQuery({
    enabled,
    queryKey: categoryListKey(workspaceId, type),
    queryFn: async ({ signal }) => {
      const categories: Category[] = [];
      const limit = 100;
      let total: number;
      do {
        const page = await api.get<Page<Category>>(`/api/workspaces/${workspaceId}/categories`, {
          query: { type, limit, offset: categories.length },
          signal,
        });
        if (page.items.length === 0) break;
        categories.push(...page.items);
        total = page.total;
      } while (categories.length < total);
      return categories;
    },
  });
}
