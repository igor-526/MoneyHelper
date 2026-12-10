import { useMutation, useQueryClient } from "@tanstack/react-query";
import { exchangeRatesQueryKey } from "@/features/exchange-rates/useExchangeRates";
import { useApiClient } from "@/shared/api";
import { useCurrentWorkspaceId } from "@/features/workspaces/WorkspaceContext";
import { walletsQueryKey } from "./useWallets";
import { toApiError } from "@/shared/errors";
import { invalidateSharedWalletCaches } from "./invalidateSharedWalletCaches";

export function useDeleteWallet() {
  const api = useApiClient();
  const queryClient = useQueryClient();
  const workspaceId = useCurrentWorkspaceId();
  return useMutation({
    mutationFn: ({ id, confirmDelete }: { id: string; confirmDelete: boolean }) =>
      api.delete<undefined>(`/api/workspaces/${workspaceId}/wallets/${id}`, {
        query: { confirm_delete: confirmDelete || undefined },
      }),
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
