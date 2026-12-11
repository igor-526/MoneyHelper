import { useQuery } from "@tanstack/react-query";
import type { CategoryType } from "@/features/categories/Category";
import { useCurrentWorkspaceId } from "@/features/workspaces/WorkspaceContext";
import { useApiClient } from "@/shared/api";

interface TagsResponse {
  items: string[];
}

export function tagsQueryKey(workspaceId: string, type?: CategoryType) {
  return type ? (["tags", workspaceId, type] as const) : (["tags", workspaceId] as const);
}

/** Фактические теги операций текущего воркспейса: без `type` — общие подсказки, с `type` — для фильтров. */
export function useTags(type?: CategoryType, enabled = true) {
  const api = useApiClient();
  const workspaceId = useCurrentWorkspaceId();
  return useQuery({
    enabled,
    queryKey: type ? tagsQueryKey(workspaceId, type) : [...tagsQueryKey(workspaceId), "all"],
    queryFn: async ({ signal }) => {
      const response = await api.get<TagsResponse>(`/api/workspaces/${workspaceId}/tags`, {
        query: type ? { type } : undefined,
        signal,
      });
      return response.items;
    },
  });
}
