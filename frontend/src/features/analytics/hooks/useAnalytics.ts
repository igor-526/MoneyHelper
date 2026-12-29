import { useQuery } from "@tanstack/react-query";
import { useApiClient } from "@/api";
import { getAnalytics } from "@/features/analytics/services/analytics";
import { useCurrentWorkspaceId } from "@/features/workspaces/hooks/WorkspaceContext";
import type { AnalyticsFilters } from "@/types/api/analytics";

export function analyticsQueryKey(workspaceId: string) {
  return ["analytics", workspaceId] as const;
}

export function useAnalytics(filters: AnalyticsFilters, enabled = true) {
  const api = useApiClient();
  const workspaceId = useCurrentWorkspaceId();
  return useQuery({
    enabled,
    queryKey: [...analyticsQueryKey(workspaceId), filters],
    queryFn: ({ signal }) => getAnalytics(api, workspaceId, filters, signal),
  });
}
