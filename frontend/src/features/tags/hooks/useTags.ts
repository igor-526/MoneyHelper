import { useQuery } from "@tanstack/react-query";
import { useApiClient } from "@/api";
import { getTags } from "@/features/tags/services/tags";
import { useCurrentWorkspaceId } from "@/features/workspaces/hooks/WorkspaceContext";
import type { CategoryType } from "@/types/api/categories";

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
    queryFn: ({ signal }) => getTags(api, workspaceId, type, signal),
  });
}
