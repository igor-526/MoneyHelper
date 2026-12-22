import { useMutation, useQueryClient } from "@tanstack/react-query";
import { invalidateOperationCaches } from "./invalidateOperationCaches";
import { useApiClient } from "@/api";
import { createTransaction } from "@/features/transactions/services/transactions";
import { useCurrentWorkspaceId } from "@/features/workspaces/hooks/WorkspaceContext";
import type { TransactionFormValues } from "@/types/api/transactions";

/** 400 по полям обрабатывает сама форма (`applyFieldErrors`), поэтому глобальный toast отключён. */
export function useCreateTransaction() {
  const api = useApiClient();
  const queryClient = useQueryClient();
  const workspaceId = useCurrentWorkspaceId();
  return useMutation({
    mutationFn: (values: TransactionFormValues) => createTransaction(api, workspaceId, values),
    meta: { silent: true },
    onSuccess: () => {
      invalidateOperationCaches(queryClient, workspaceId);
    },
  });
}
