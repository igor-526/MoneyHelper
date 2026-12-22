import { useQuery } from "@tanstack/react-query";
import { useApiClient } from "@/api";
import { getCategories } from "@/features/categories/services/categories";
import { useCurrentWorkspaceId } from "@/features/workspaces/hooks/WorkspaceContext";
import type { CategoryType } from "@/types/api/categories";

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
    queryFn: ({ signal }) => getCategories(api, workspaceId, type, signal),
  });
}
