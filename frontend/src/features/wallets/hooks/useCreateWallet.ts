import { useMutation, useQueryClient } from "@tanstack/react-query";
import { invalidateSharedWalletCaches } from "./invalidateSharedWalletCaches";
import { walletsQueryKey } from "./useWallets";
import { useApiClient } from "@/api";
import { exchangeRatesQueryKey } from "@/features/exchange-rates/hooks/useExchangeRates";
import { createWallet } from "@/features/wallets/services/wallets";
import { useCurrentWorkspaceId } from "@/features/workspaces/hooks/WorkspaceContext";
import type { WalletFormValues } from "@/types/api/wallets";

/** 400 по полям обрабатывает сама форма (`applyFieldErrors`), поэтому глобальный toast отключён. */
export function useCreateWallet() {
  const api = useApiClient();
  const queryClient = useQueryClient();
  const workspaceId = useCurrentWorkspaceId();
  return useMutation({
    mutationFn: (values: WalletFormValues) => createWallet(api, workspaceId, values),
    meta: { silent: true },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: walletsQueryKey(workspaceId) });
      queryClient.invalidateQueries({ queryKey: exchangeRatesQueryKey(workspaceId) });
      void invalidateSharedWalletCaches(queryClient);
    },
  });
}
