import { useQuery } from "@tanstack/react-query";
import { useApiClient } from "@/shared/api";
import type { Page } from "@/shared/api";
import { useCurrentWorkspaceId } from "@/features/workspaces/WorkspaceContext";
import type { Wallet } from "./Wallet";

export function walletsQueryKey(workspaceId: string) {
  return ["wallets", workspaceId] as const;
}

export function useWallets() {
  const api = useApiClient();
  const workspaceId = useCurrentWorkspaceId();
  return useQuery({
    queryKey: walletsQueryKey(workspaceId),
    queryFn: async ({ signal }) => {
      const wallets: Wallet[] = [];
      const limit = 100;
      let total: number;
      do {
        const page = await api.get<Page<Wallet>>(`/api/workspaces/${workspaceId}/wallets`, {
          query: { limit, offset: wallets.length },
          signal,
        });
        if (page.items.length === 0) break;
        wallets.push(...page.items);
        total = page.total;
      } while (wallets.length < total);
      return wallets;
    },
  });
}
