import { useQuery } from "@tanstack/react-query";
import { useApiClient } from "@/api";
import { getCurrencies } from "@/features/currencies/services/currencies";

export const CURRENCIES_QUERY_KEY = ["currencies"] as const;

/** Справочник валют мал (сейчас 3), поэтому одной страницы с максимальным limit достаточно. */
export function useCurrencies() {
  const api = useApiClient();
  return useQuery({
    queryKey: CURRENCIES_QUERY_KEY,
    queryFn: ({ signal }) => getCurrencies(api, signal),
  });
}
