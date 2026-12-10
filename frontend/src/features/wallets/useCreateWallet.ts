import { useMutation, useQueryClient } from "@tanstack/react-query";
import { exchangeRatesQueryKey } from "@/features/exchange-rates/useExchangeRates";
import { useApiClient } from "@/shared/api";
import { useCurrentWorkspaceId } from "@/features/workspaces/WorkspaceContext";
import type { Wallet, WalletFormValues } from "./Wallet";
import { walletsQueryKey } from "./useWallets";
import { invalidateSharedWalletCaches } from "./invalidateSharedWalletCaches";

/** 400 по полям обрабатывает сама форма (`applyFieldErrors`), поэтому глобальный toast отключён. */
export function useCreateWallet() {
  const api = useApiClient();
  const queryClient = useQueryClient();
  const workspaceId = useCurrentWorkspaceId();
  return useMutation({
    mutationFn: (values: WalletFormValues) =>
      api.post<Wallet>(`/api/workspaces/${workspaceId}/wallets`, values),
    meta: { silent: true },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: walletsQueryKey(workspaceId) });
      queryClient.invalidateQueries({ queryKey: exchangeRatesQueryKey(workspaceId) });
      void invalidateSharedWalletCaches(queryClient);
    },
  });
}
