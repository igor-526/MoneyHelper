import { useQuery } from "@tanstack/react-query";
import { useApiClient } from "@/api";
import { getWalletRates } from "@/features/wallets/services/wallets";
import { useCurrentWorkspaceId } from "@/features/workspaces/hooks/WorkspaceContext";

/** Без `walletId` — префикс всех курсов воркспейса (для инвалидации). */
export function walletRatesQueryKey(workspaceId: string, walletId?: string) {
  return walletId === undefined
    ? (["wallet-rates", workspaceId] as const)
    : (["wallet-rates", workspaceId, walletId] as const);
}

/** Курс кошелька к валюте воркспейса (029) — независимый от `useWalletBalances` запрос. */
export function useWalletRates(walletId: string) {
  const api = useApiClient();
  const workspaceId = useCurrentWorkspaceId();
  return useQuery({
    queryKey: walletRatesQueryKey(workspaceId, walletId),
    queryFn: ({ signal }) => getWalletRates(api, workspaceId, walletId, signal),
  });
}
