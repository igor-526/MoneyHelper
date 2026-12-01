import { useQuery } from "@tanstack/react-query";
import { useCurrentWorkspaceId } from "@/features/workspaces/WorkspaceContext";
import { useApiClient } from "@/shared/api";

export interface ExchangeCurrency {
  id: string;
  code: string;
}

export interface ExchangeRate {
  workspace_amount: string;
  wallet_amount: string;
}

export interface ExchangeSource {
  id: string;
  name: string;
  rate: ExchangeRate | null;
  fixed_rates?: { target_currency: ExchangeCurrency; rate: string }[];
}

export interface CurrencySources {
  currency: ExchangeCurrency;
  wallets: ExchangeSource[];
}

interface ExchangeRates {
  workspace_currency: ExchangeCurrency;
  currencies: CurrencySources[];
}

export function exchangeRatesQueryKey(workspaceId: string) {
  return ["exchange-rates", workspaceId] as const;
}

export function useExchangeRates() {
  const api = useApiClient();
  const workspaceId = useCurrentWorkspaceId();
  return useQuery({
    queryKey: exchangeRatesQueryKey(workspaceId),
    queryFn: ({ signal }) =>
      api.get<ExchangeRates>(`/api/workspaces/${workspaceId}/exchange-rates`, { signal }),
  });
}
