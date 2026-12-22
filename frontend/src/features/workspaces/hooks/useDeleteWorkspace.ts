import { useMutation, useQueryClient } from "@tanstack/react-query";
import { WORKSPACES_QUERY_KEY } from "./useWorkspaces";
import { useApiClient } from "@/api";
import { invalidateSharedWalletCaches } from "@/features/wallets/hooks/invalidateSharedWalletCaches";
import { deleteWorkspace } from "@/features/workspaces/services/workspaces";

/**
 * Удаление воркспейса — каскадное и безусловное на backend (020), без специфичных ошибок вроде 409
 * «есть операции» у кошельков/категорий, поэтому без `meta: { silent: true }` и без `onError`.
 */
export function useDeleteWorkspace() {
  const api = useApiClient();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => deleteWorkspace(api, id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: WORKSPACES_QUERY_KEY });
      void invalidateSharedWalletCaches(queryClient);
    },
  });
}
