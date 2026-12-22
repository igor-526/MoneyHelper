import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useApiClient } from "@/api";
import { exchangeRateHistoryQueryKey } from "@/features/exchange-rates/hooks/useExchangeRateHistory";
import { exchangeRatesQueryKey } from "@/features/exchange-rates/hooks/useExchangeRates";
import {
  getFixedRates,
  saveFixedRate,
  deleteFixedRate,
} from "@/features/fixed-rates/services/fixed-rates";
import { invalidateSharedWalletCaches } from "@/features/wallets/hooks/invalidateSharedWalletCaches";
import { useCurrentWorkspaceId } from "@/features/workspaces/hooks/WorkspaceContext";
import type { FixedRateValues } from "@/types/api/fixed-rates";

function fixedRatesKey(workspaceId: string) {
  return ["fixed-rates", workspaceId] as const;
}

export function useFixedRates(query: { limit: number; offset: number }) {
  const workspaceId = useCurrentWorkspaceId();
  const api = useApiClient();
  return useQuery({
    queryKey: [...fixedRatesKey(workspaceId), query],
    queryFn: ({ signal }) => getFixedRates(api, workspaceId, query, signal),
  });
}

export function useSaveFixedRate(id?: string) {
  const api = useApiClient();
  const workspaceId = useCurrentWorkspaceId();
  const invalidateRates = useInvalidateRates();
  return useMutation({
    mutationFn: (values: FixedRateValues) => saveFixedRate(api, workspaceId, id, values),
    meta: { silent: true },
    onSuccess: invalidateRates,
  });
}

export function useDeleteFixedRate() {
  const api = useApiClient();
  const workspaceId = useCurrentWorkspaceId();
  const invalidateRates = useInvalidateRates();
  return useMutation({
    mutationFn: (id: string) => deleteFixedRate(api, workspaceId, id),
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
