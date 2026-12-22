import { useMutation, useQueryClient } from "@tanstack/react-query";
import { invalidateOperationCaches } from "./invalidateOperationCaches";
import { useApiClient } from "@/api";
import { operationBatch } from "@/features/transactions/services/transactions";
import { useCurrentWorkspaceId } from "@/features/workspaces/hooks/WorkspaceContext";
import type { CategoryType } from "@/types/api/categories";
import type { BatchAction } from "@/types/api/transactions";

export function useOperationBatch(kind: CategoryType) {
  const api = useApiClient();
  const workspaceId = useCurrentWorkspaceId();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (action: BatchAction) => operationBatch(api, workspaceId, kind, action),
    onSuccess: () => invalidateOperationCaches(queryClient, workspaceId),
  });
}
