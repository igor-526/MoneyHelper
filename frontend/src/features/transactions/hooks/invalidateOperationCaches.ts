import type { QueryClient } from "@tanstack/react-query";
import { topupsQueryKey } from "./useTopups";
import { transactionsQueryKey } from "./useTransactions";
import { analyticsQueryKey } from "@/features/analytics/hooks/useAnalytics";
import { exchangeRateHistoryQueryKey } from "@/features/exchange-rates/hooks/useExchangeRateHistory";
import { exchangeRatesQueryKey } from "@/features/exchange-rates/hooks/useExchangeRates";
import { tagsQueryKey } from "@/features/tags/hooks/useTags";
import { invalidateSharedWalletCaches } from "@/features/wallets/hooks/invalidateSharedWalletCaches";
import { walletRatesQueryKey } from "@/features/wallets/hooks/useWalletRates";

/** Всё, что зависит от пополнений и расходов: списки, курсы кошельков и аналитика воркспейса. */
export function invalidateOperationCaches(queryClient: QueryClient, workspaceId: string) {
  void invalidateSharedWalletCaches(queryClient);
  for (const queryKey of [
    transactionsQueryKey(workspaceId),
    topupsQueryKey(workspaceId),
    walletRatesQueryKey(workspaceId),
    analyticsQueryKey(workspaceId),
    exchangeRateHistoryQueryKey(workspaceId),
    exchangeRatesQueryKey(workspaceId),
    tagsQueryKey(workspaceId),
  ]) {
    queryClient.invalidateQueries({ queryKey });
  }
}
