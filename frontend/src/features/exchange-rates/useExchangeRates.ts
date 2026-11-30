import { useQuery } from "@tanstack/react-query";
import { useCurrentWorkspaceId } from "@/features/workspaces/WorkspaceContext";
import { useApiClient } from "@/shared/api";

interface Currency {
  id: string;
  code: string;
}

export interface ExchangeRate {
  workspace_amount: string;
  wallet_amount: string;
}

export interface CurrencySources {
  currency: Currency;
  wallets: { id: string; name: string; rate: ExchangeRate | null }[];
}

interface ExchangeRates {
  workspace_currency: Currency;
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
