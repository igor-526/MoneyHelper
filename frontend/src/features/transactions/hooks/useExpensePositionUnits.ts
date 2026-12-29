import { useQuery } from "@tanstack/react-query";
import { useApiClient } from "@/api";
import { getExpensePositionUnits } from "@/features/transactions/services/expensePositionUnits";

export function useExpensePositionUnits(enabled: boolean) {
  const api = useApiClient();
  return useQuery({
    queryKey: ["expense-position-units"],
    queryFn: ({ signal }) => getExpensePositionUnits(api, signal),
    enabled,
    staleTime: Infinity,
  });
}
