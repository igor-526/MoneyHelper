import { useQuery } from "@tanstack/react-query";
import { useApiClient } from "@/api";
import { getAvailableWallets } from "@/features/wallets/services/wallets";
import { useCurrentWorkspaceId } from "@/features/workspaces/hooks/WorkspaceContext";

export function useAvailableWallets(enabled: boolean) {
  const api = useApiClient();
  const workspaceId = useCurrentWorkspaceId();
  return useQuery({
    queryKey: ["available-wallets", workspaceId],
    enabled,
    queryFn: ({ signal }) => getAvailableWallets(api, workspaceId, signal),
  });
}
