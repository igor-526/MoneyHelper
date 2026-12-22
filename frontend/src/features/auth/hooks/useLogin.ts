import { useMutation, useQueryClient } from "@tanstack/react-query";
import { SESSION_QUERY_KEY } from "./session";
import { useApiClient } from "@/api";
import { login } from "@/features/auth/services/auth";
import type { LoginInput } from "@/types/api/auth";

/**
 * `meta.silent: true`: компонент сам решает, как показать ошибку (инлайн для unauthorized, toast для
 * остальных) — см. `LoginPage`. `/login` уже возвращает пользователя, поэтому лишний запрос `/me` не нужен.
 */
export function useLogin() {
  const api = useApiClient();
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (input: LoginInput) => login(api, input),
    meta: { silent: true },
    onSuccess: (user) => {
      queryClient.setQueryData(SESSION_QUERY_KEY, user);
    },
  });
}
