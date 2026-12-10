import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useCurrentWorkspaceId } from "@/features/workspaces/WorkspaceContext";
import { useApiClient } from "@/shared/api";
import { toApiError } from "@/shared/errors";
import { invalidateSharedWalletCaches } from "./invalidateSharedWalletCaches";
import type { Wallet } from "./Wallet";

export interface AttachWalletValues {
  wallet_id: string;
  auto_topup_category_id?: string | null;
}

export function useAttachWallet() {
  const api = useApiClient();
  const workspaceId = useCurrentWorkspaceId();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (values: AttachWalletValues) =>
      api.post<Wallet>(`/api/workspaces/${workspaceId}/wallets/attach`, values),
    meta: { silent: true },
    onSuccess: () => invalidateSharedWalletCaches(queryClient),
    onError: (error) => {
      if (toApiError(error).kind === "conflict") {
        void invalidateSharedWalletCaches(queryClient);
      }
    },
  });
}
