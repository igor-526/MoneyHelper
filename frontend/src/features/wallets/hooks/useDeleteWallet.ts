import { useMutation, useQueryClient } from "@tanstack/react-query";
import { invalidateSharedWalletCaches } from "./invalidateSharedWalletCaches";
import { walletsQueryKey } from "./useWallets";
import { useApiClient } from "@/api";
import { exchangeRatesQueryKey } from "@/features/exchange-rates/hooks/useExchangeRates";
import { deleteWallet } from "@/features/wallets/services/wallets";
import { useCurrentWorkspaceId } from "@/features/workspaces/hooks/WorkspaceContext";
import { toApiError } from "@/lib/errors";

export function useDeleteWallet() {
  const api = useApiClient();
  const queryClient = useQueryClient();
  const workspaceId = useCurrentWorkspaceId();
  return useMutation({
    mutationFn: (input: { id: string; confirmDelete: boolean }) =>
      deleteWallet(api, workspaceId, input),
    meta: {
      errorMessages: {
        conflict:
          "Подключения кошелька изменились. Список обновлён. Проверьте предупреждение и повторите действие.",
      },
    },
    onError: (error) => {
      if (toApiError(error).kind === "conflict") {
        void invalidateSharedWalletCaches(queryClient);
      }
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: walletsQueryKey(workspaceId) });
      queryClient.invalidateQueries({ queryKey: exchangeRatesQueryKey(workspaceId) });
      void invalidateSharedWalletCaches(queryClient);
    },
  });
}
