import { useQuery } from "@tanstack/react-query";
import { useCurrentWorkspaceId } from "@/features/workspaces/WorkspaceContext";
import { type Page, useApiClient } from "@/shared/api";
import type { Wallet } from "./Wallet";

export function useAvailableWallets(enabled: boolean) {
  const api = useApiClient();
  const workspaceId = useCurrentWorkspaceId();
  return useQuery({
    queryKey: ["available-wallets", workspaceId],
    enabled,
    queryFn: async ({ signal }) => {
      const wallets: Wallet[] = [];
      let total: number;
      do {
        const page = await api.get<Page<Wallet>>(
          `/api/workspaces/${workspaceId}/wallets/available`,
          { query: { limit: 100, offset: wallets.length }, signal },
        );
        if (!page.items.length) break;
        wallets.push(...page.items);
        total = page.total;
      } while (wallets.length < total);
      return wallets;
    },
  });
}
