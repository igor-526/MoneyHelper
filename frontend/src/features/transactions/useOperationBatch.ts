import { useMutation, useQueryClient } from "@tanstack/react-query";
import type { CategoryType } from "@/features/categories/Category";
import { useCurrentWorkspaceId } from "@/features/workspaces/WorkspaceContext";
import { useApiClient } from "@/shared/api";
import { invalidateOperationCaches } from "./invalidateOperationCaches";

type BatchAction = { ids: string[]; category_id?: string };

export function useOperationBatch(kind: CategoryType) {
  const api = useApiClient();
  const workspaceId = useCurrentWorkspaceId();
  const queryClient = useQueryClient();
  const resource = kind === "expense" ? "transactions" : "topups";
  return useMutation({
    mutationFn: (body: BatchAction) => {
      const action = body.category_id ? "move" : "delete";
      return api.post<void>(`/api/workspaces/${workspaceId}/${resource}/bulk/${action}`, body);
    },
    onSuccess: () => invalidateOperationCaches(queryClient, workspaceId),
  });
}
