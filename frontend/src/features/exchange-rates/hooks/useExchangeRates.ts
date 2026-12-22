import { useQuery } from "@tanstack/react-query";
import { useApiClient } from "@/api";
import { getExchangeRates } from "@/features/exchange-rates/services/exchange-rates";
import { useCurrentWorkspaceId } from "@/features/workspaces/hooks/WorkspaceContext";

export function exchangeRatesQueryKey(workspaceId: string) {
  return ["exchange-rates", workspaceId] as const;
}

export function useExchangeRates() {
  const api = useApiClient();
  const workspaceId = useCurrentWorkspaceId();
  return useQuery({
    queryKey: exchangeRatesQueryKey(workspaceId),
    queryFn: ({ signal }) => getExchangeRates(api, workspaceId, signal),
  });
}
