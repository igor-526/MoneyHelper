import { useQuery } from "@tanstack/react-query";
import { useApiClient } from "@/api";
import { getExchangeRateHistory } from "@/features/exchange-rates/services/exchange-rates";
import { useCurrentWorkspaceId } from "@/features/workspaces/hooks/WorkspaceContext";
import { toTagQueryParams } from "@/lib/tagFilter";
import type { DateRangeQuery } from "@/types/dateRange";
import type { TagFilterValue } from "@/types/tagFilter";

export function exchangeRateHistoryQueryKey(workspaceId: string) {
  return ["exchange-rate-history", workspaceId] as const;
}

export function useExchangeRateHistory(
  currencyId: string | undefined,
  range: DateRangeQuery,
  walletId?: string,
  tagFilter?: TagFilterValue,
) {
  const api = useApiClient();
  const workspaceId = useCurrentWorkspaceId();
  const tagQuery = toTagQueryParams(tagFilter ?? {});
  return useQuery({
    queryKey: [
      ...exchangeRateHistoryQueryKey(workspaceId),
      currencyId,
      walletId,
      range,
      tagQuery.tags,
      tagQuery.untagged,
    ],
    enabled: currencyId !== undefined,
    queryFn: ({ signal }) =>
      getExchangeRateHistory(api, workspaceId, currencyId, range, walletId, tagQuery, signal),
  });
}
