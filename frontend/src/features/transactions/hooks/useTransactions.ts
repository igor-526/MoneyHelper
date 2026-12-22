import { useQuery } from "@tanstack/react-query";
import { useApiClient } from "@/api";
import { getTransactions, getTransaction } from "@/features/transactions/services/transactions";
import { useCurrentWorkspaceId } from "@/features/workspaces/hooks/WorkspaceContext";
import type { OperationFilters, OperationPagination } from "@/types/api/transactions";

export const DEFAULT_PAGE_SIZE = 20;

export function transactionsQueryKey(workspaceId: string) {
  return ["transactions", workspaceId] as const;
}

function transactionListKey(
  workspaceId: string,
  filters: OperationFilters,
  pagination: OperationPagination,
) {
  return [...transactionsQueryKey(workspaceId), { ...filters, ...pagination }] as const;
}

/**
 * Список расходов (`GET /transactions` возвращает только расходы). В отличие от `useWallets`/`useCategories` — список операций растёт без ограничения, поэтому реальная
 * серверная пагинация; возвращает весь `Page<Transaction>` (не только `items`) — `total` нужен для пагинации.
 */
export function useTransactions(filters: OperationFilters, pagination: OperationPagination) {
  const api = useApiClient();
  const workspaceId = useCurrentWorkspaceId();
  return useQuery({
    queryKey: transactionListKey(workspaceId, filters, pagination),
    queryFn: ({ signal }) => getTransactions(api, workspaceId, filters, pagination, signal),
  });
}

export function useTransaction(id: string | undefined) {
  const api = useApiClient();
  const workspaceId = useCurrentWorkspaceId();
  return useQuery({
    queryKey: [...transactionsQueryKey(workspaceId), id],
    enabled: id !== undefined,
    queryFn: ({ signal }) => getTransaction(api, workspaceId, id, signal),
  });
}
