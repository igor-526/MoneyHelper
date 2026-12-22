import type { QueryClient } from "@tanstack/react-query";

const SHARED_WALLET_KEYS = [
  "wallets",
  "available-wallets",
  "wallet-rates",
  "transactions",
  "topups",
  "fixed-rates",
  "analytics",
  "exchange-rate-history",
  "exchange-rates",
  "categories",
  "tags",
  "ai-expense-job-result",
] as const;

export function invalidateSharedWalletCaches(queryClient: QueryClient) {
  return Promise.all(
    SHARED_WALLET_KEYS.map((key) => queryClient.invalidateQueries({ queryKey: [key] })),
  );
}
