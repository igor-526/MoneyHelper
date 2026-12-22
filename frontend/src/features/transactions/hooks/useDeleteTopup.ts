import { useMutation, useQueryClient } from "@tanstack/react-query";
import { invalidateOperationCaches } from "./invalidateOperationCaches";
import { useApiClient } from "@/api";
import { deleteTopup } from "@/features/transactions/services/transactions";
import { useCurrentWorkspaceId } from "@/features/workspaces/hooks/WorkspaceContext";

/**
 * Без `meta: { silent: true }` и без `onError` — 409 у операций не возникает, но паттерн
 * `useDeleteWallet`/`useDeleteCategory` сохранён для единообразия и на случай будущих правил (design.md).
 */
export function useDeleteTopup() {
  const api = useApiClient();
  const queryClient = useQueryClient();
  const workspaceId = useCurrentWorkspaceId();
  return useMutation({
    mutationFn: (id: string) => deleteTopup(api, workspaceId, id),
    onSuccess: () => {
      invalidateOperationCaches(queryClient, workspaceId);
    },
  });
}
