import { useQuery } from "@tanstack/react-query";
import { useApiClient } from "@/api";
import { getWorkspaceHasWallets } from "@/features/wallets/services/wallets";

/** Есть ли в воркспейсе кошельки: от этого зависит, можно ли менять его валюту (backend вернёт 409). */
export function useWorkspaceHasWallets(workspaceId: string | undefined) {
  const api = useApiClient();
  return useQuery({
    queryKey: ["workspace-has-wallets", workspaceId],
    enabled: workspaceId !== undefined,
    queryFn: ({ signal }) => getWorkspaceHasWallets(api, workspaceId, signal),
  });
}
