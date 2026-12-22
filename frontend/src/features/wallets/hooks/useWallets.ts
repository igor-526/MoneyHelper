import { useQuery } from "@tanstack/react-query";
import { useApiClient } from "@/api";
import { getWallets } from "@/features/wallets/services/wallets";
import { useCurrentWorkspaceId } from "@/features/workspaces/hooks/WorkspaceContext";

export function walletsQueryKey(workspaceId: string) {
  return ["wallets", workspaceId] as const;
}

export function useWallets() {
  const api = useApiClient();
  const workspaceId = useCurrentWorkspaceId();
  return useQuery({
    queryKey: walletsQueryKey(workspaceId),
    queryFn: ({ signal }) => getWallets(api, workspaceId, signal),
  });
}
