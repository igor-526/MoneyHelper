import { useQuery } from "@tanstack/react-query";
import { useCurrentWorkspaceId } from "@/features/workspaces/WorkspaceContext";
import { useApiClient } from "@/shared/api";
import type { DateRangeQuery } from "@/shared/ui";

export interface ExchangeRatePoint {
  date: string;
  rate: string;
}

export interface ExchangeRateHistory {
  base_currency_id: string;
  quote_currency_id: string;
  points: ExchangeRatePoint[];
  wallet_points: Record<string, ExchangeRatePoint[]>;
}

export function exchangeRateHistoryQueryKey(workspaceId: string) {
  return ["exchange-rate-history", workspaceId] as const;
}

export function useExchangeRateHistory(
  currencyId: string | undefined,
  range: DateRangeQuery,
  walletId?: string,
) {
  const api = useApiClient();
  const workspaceId = useCurrentWorkspaceId();
  return useQuery({
    queryKey: [...exchangeRateHistoryQueryKey(workspaceId), currencyId, walletId, range],
    enabled: currencyId !== undefined,
    queryFn: ({ signal }) =>
      api.get<ExchangeRateHistory>(`/api/workspaces/${workspaceId}/analytics/rates`, {
        query: {
          currency_id: currencyId,
          wallet_id: walletId,
          include_excluded: range.includeExcluded || undefined,
          date_from: range.dateFrom,
          date_to: range.dateTo?.replace(/T23:59:59$/, "T23:59:59.999999"),
        },
        signal,
      }),
  });
}
