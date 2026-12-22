import { useMutation, useQueryClient } from "@tanstack/react-query";
import { invalidateOperationCaches } from "./invalidateOperationCaches";
import { useApiClient } from "@/api";
import { updateTransaction } from "@/features/transactions/services/transactions";
import { useCurrentWorkspaceId } from "@/features/workspaces/hooks/WorkspaceContext";
import type { TransactionFormValues } from "@/types/api/transactions";

/** 400 по полям обрабатывает сама форма (`applyFieldErrors`), поэтому глобальный toast отключён. */
export function useUpdateTransaction() {
  const api = useApiClient();
  const queryClient = useQueryClient();
  const workspaceId = useCurrentWorkspaceId();
  return useMutation({
    mutationFn: (input: { id: string; values: TransactionFormValues }) =>
      updateTransaction(api, workspaceId, input),
    meta: { silent: true },
    onSuccess: () => {
      invalidateOperationCaches(queryClient, workspaceId);
    },
  });
}
