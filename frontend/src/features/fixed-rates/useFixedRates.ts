import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { exchangeRateHistoryQueryKey } from "@/features/exchange-rates/useExchangeRateHistory";
import { exchangeRatesQueryKey } from "@/features/exchange-rates/useExchangeRates";
import { useCurrentWorkspaceId } from "@/features/workspaces/WorkspaceContext";
import { type Page, useApiClient } from "@/shared/api";
import { invalidateSharedWalletCaches } from "@/features/wallets/invalidateSharedWalletCaches";

export interface FixedRateValues {
  wallet_id: string;
  target_currency_id: string;
  rate: string;
  occurred_at: string;
}

export interface FixedRate extends FixedRateValues {
  id: string;
}

function fixedRatesKey(workspaceId: string) {
  return ["fixed-rates", workspaceId] as const;
}

export function useFixedRates(query: { limit: number; offset: number }) {
  const workspaceId = useCurrentWorkspaceId();
  const api = useApiClient();
  return useQuery({
    queryKey: [...fixedRatesKey(workspaceId), query],
    queryFn: ({ signal }) =>
      api.get<Page<FixedRate>>(`/api/workspaces/${workspaceId}/fixed-rates`, {
        query: { ...query },
        signal,
      }),
  });
}

export function useSaveFixedRate(id?: string) {
  const api = useApiClient();
  const workspaceId = useCurrentWorkspaceId();
  const invalidateRates = useInvalidateRates();
  const url = `/api/workspaces/${workspaceId}/fixed-rates`;
  return useMutation({
    mutationFn: (values: FixedRateValues) =>
      id ? api.put<FixedRate>(`${url}/${id}`, values) : api.post<FixedRate>(url, values),
    meta: { silent: true },
    onSuccess: invalidateRates,
  });
}

export function useDeleteFixedRate() {
  const api = useApiClient();
  const workspaceId = useCurrentWorkspaceId();
  const invalidateRates = useInvalidateRates();
  return useMutation({
    mutationFn: (id: string) => api.delete(`/api/workspaces/${workspaceId}/fixed-rates/${id}`),
    onSuccess: invalidateRates,
  });
}

function useInvalidateRates() {
  const workspaceId = useCurrentWorkspaceId();
  const queryClient = useQueryClient();
  return async () => {
    await Promise.all([
      invalidateSharedWalletCaches(queryClient),
      queryClient.invalidateQueries({ queryKey: fixedRatesKey(workspaceId) }),
      queryClient.invalidateQueries({ queryKey: exchangeRatesQueryKey(workspaceId) }),
      queryClient.invalidateQueries({ queryKey: exchangeRateHistoryQueryKey(workspaceId) }),
    ]);
  };
}
