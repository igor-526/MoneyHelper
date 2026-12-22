import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useApiClient } from "@/api";
import { SESSION_QUERY_KEY } from "@/features/auth/hooks/session";
import { logout } from "@/features/settings/services/settings";

/**
 * Сессия сбрасывается независимо от результата запроса: backend отвечает 204 почти всегда (logout
 * не бросает ошибку без сессии), а при сетевом сбое cookies всё равно истекут по TTL.
 */
export function useLogout() {
  const api = useApiClient();
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: () => logout(api),
    onSettled: () => {
      queryClient.setQueryData(SESSION_QUERY_KEY, null);
    },
  });
}
