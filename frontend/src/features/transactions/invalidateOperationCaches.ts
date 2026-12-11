import type { QueryClient } from "@tanstack/react-query";
import { exchangeRateHistoryQueryKey } from "@/features/exchange-rates/useExchangeRateHistory";
import { analyticsQueryKey } from "@/features/analytics/useAnalytics";
import { exchangeRatesQueryKey } from "@/features/exchange-rates/useExchangeRates";
import { walletRatesQueryKey } from "@/features/wallets/useWalletRates";
import { tagsQueryKey } from "@/features/tags/useTags";
import { topupsQueryKey } from "./useTopups";
import { transactionsQueryKey } from "./useTransactions";
import { invalidateSharedWalletCaches } from "@/features/wallets/invalidateSharedWalletCaches";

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
