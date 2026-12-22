import { useMutation, useQueryClient } from "@tanstack/react-query";
import { invalidateSharedWalletCaches } from "./invalidateSharedWalletCaches";
import { useApiClient } from "@/api";
import { attachWallet } from "@/features/wallets/services/wallets";
import { useCurrentWorkspaceId } from "@/features/workspaces/hooks/WorkspaceContext";
import { toApiError } from "@/lib/errors";
import type { AttachWalletValues } from "@/types/api/wallets";

export function useAttachWallet() {
  const api = useApiClient();
  const workspaceId = useCurrentWorkspaceId();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (values: AttachWalletValues) => attachWallet(api, workspaceId, values),
    meta: { silent: true },
    onSuccess: () => invalidateSharedWalletCaches(queryClient),
    onError: (error) => {
      if (toApiError(error).kind === "conflict") {
        void invalidateSharedWalletCaches(queryClient);
      }
    },
  });
}
