import { useMutation, useQueryClient } from "@tanstack/react-query";
import type { CategoryType } from "@/features/categories/Category";
import { useCurrentWorkspaceId } from "@/features/workspaces/WorkspaceContext";
import { useApiClient } from "@/shared/api";
import { invalidateOperationCaches } from "./invalidateOperationCaches";

export type BatchAction =
  | { kind: "delete"; ids: string[] }
  | { kind: "move"; ids: string[]; category_id: string }
  | { kind: "tags"; ids: string[]; tags: string[] };

export function useOperationBatch(kind: CategoryType) {
  const api = useApiClient();
  const workspaceId = useCurrentWorkspaceId();
  const queryClient = useQueryClient();
  const resource = kind === "expense" ? "transactions" : "topups";
  return useMutation({
    mutationFn: (action: BatchAction) => {
      if (action.kind === "move") {
        return api.post<void>(`/api/workspaces/${workspaceId}/${resource}/bulk/move`, {
          ids: action.ids,
          category_id: action.category_id,
        });
      }
      if (action.kind === "tags") {
        return api.post<void>(`/api/workspaces/${workspaceId}/${resource}/bulk/tags`, {
          ids: action.ids,
          tags: action.tags,
        });
      }
      return api.post<void>(`/api/workspaces/${workspaceId}/${resource}/bulk/delete`, {
        ids: action.ids,
      });
    },
    onSuccess: () => invalidateOperationCaches(queryClient, workspaceId),
  });
}
