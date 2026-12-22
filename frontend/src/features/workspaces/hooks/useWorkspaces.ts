import { useQuery } from "@tanstack/react-query";
import { useApiClient } from "@/api";
import { getWorkspaces } from "@/features/workspaces/services/workspaces";

export const WORKSPACES_QUERY_KEY = ["workspaces"] as const;

/** Персональный объём воркспейсов пользователя мал (тот же аргумент, что у `useWallets`). */
export function useWorkspaces() {
  const api = useApiClient();
  return useQuery({
    queryKey: WORKSPACES_QUERY_KEY,
    queryFn: ({ signal }) => getWorkspaces(api, signal),
  });
}
