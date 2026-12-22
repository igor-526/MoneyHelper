import { useQuery } from "@tanstack/react-query";
import { useApiClient } from "@/api";
import { getTopups } from "@/features/transactions/services/transactions";
import { useCurrentWorkspaceId } from "@/features/workspaces/hooks/WorkspaceContext";
import type { OperationFilters, OperationPagination } from "@/types/api/transactions";

export function topupsQueryKey(workspaceId: string) {
  return ["topups", workspaceId] as const;
}

/** Список пополнений (`GET /topups`) с теми же фильтрами и пагинацией, что и у расходов. */
export function useTopups(filters: OperationFilters, pagination: OperationPagination) {
  const api = useApiClient();
  const workspaceId = useCurrentWorkspaceId();
  return useQuery({
    queryKey: [...topupsQueryKey(workspaceId), { ...filters, ...pagination }],
    queryFn: ({ signal }) => getTopups(api, workspaceId, filters, pagination, signal),
  });
}
