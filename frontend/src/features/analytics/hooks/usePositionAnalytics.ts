import { useQuery } from "@tanstack/react-query";
import { useApiClient } from "@/api";
import { analyticsQueryKey } from "@/features/analytics/hooks/useAnalytics";
import { getPositionAnalytics } from "@/features/analytics/services/analytics";
import { useCurrentWorkspaceId } from "@/features/workspaces/hooks/WorkspaceContext";
import type { PositionAnalyticsFilters } from "@/types/api/analytics";

export function usePositionAnalytics(filters: PositionAnalyticsFilters, enabled: boolean) {
  const api = useApiClient();
  const workspaceId = useCurrentWorkspaceId();
  return useQuery({
    enabled,
    queryKey: [...analyticsQueryKey(workspaceId), "positions", filters],
    queryFn: ({ signal }) => getPositionAnalytics(api, workspaceId, filters, signal),
  });
}
