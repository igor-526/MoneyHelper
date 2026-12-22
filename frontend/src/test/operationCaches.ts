import type { MockInstance } from "vitest";
import { expect } from "vitest";
import { analyticsQueryKey } from "@/features/analytics/hooks/useAnalytics";
import { exchangeRatesQueryKey } from "@/features/exchange-rates/hooks/useExchangeRates";
import { tagsQueryKey } from "@/features/tags/hooks/useTags";
import { topupsQueryKey } from "@/features/transactions/hooks/useTopups";
import { transactionsQueryKey } from "@/features/transactions/hooks/useTransactions";
import { walletRatesQueryKey } from "@/features/wallets/hooks/useWalletRates";

/** Проверяет, что после операции инвалидированы списки, курсы и аналитика воркспейса. */
export function expectOperationCachesInvalidated(spy: MockInstance, workspaceId: string) {
  for (const queryKey of [
    transactionsQueryKey(workspaceId),
    topupsQueryKey(workspaceId),
    walletRatesQueryKey(workspaceId),
    analyticsQueryKey(workspaceId),
    exchangeRatesQueryKey(workspaceId),
    tagsQueryKey(workspaceId),
  ]) {
    expect(spy).toHaveBeenCalledWith({ queryKey });
  }
}
