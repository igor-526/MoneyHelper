import { useMutation, useQueryClient } from "@tanstack/react-query";
import { invalidateSharedWalletCaches } from "./invalidateSharedWalletCaches";
import { walletsQueryKey } from "./useWallets";
import { useApiClient } from "@/api";
import { exchangeRatesQueryKey } from "@/features/exchange-rates/hooks/useExchangeRates";
import { updateWallet } from "@/features/wallets/services/wallets";
import { useCurrentWorkspaceId } from "@/features/workspaces/hooks/WorkspaceContext";
import type { WalletFormValues } from "@/types/api/wallets";

/** 400 по полям обрабатывает сама форма (`applyFieldErrors`), поэтому глобальный toast отключён. */
export function useUpdateWallet() {
  const api = useApiClient();
  const queryClient = useQueryClient();
  const workspaceId = useCurrentWorkspaceId();
  return useMutation({
    mutationFn: (input: { id: string; values: WalletFormValues }) =>
      updateWallet(api, workspaceId, input),
    meta: { silent: true },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: walletsQueryKey(workspaceId) });
      queryClient.invalidateQueries({ queryKey: exchangeRatesQueryKey(workspaceId) });
      void invalidateSharedWalletCaches(queryClient);
    },
  });
}
