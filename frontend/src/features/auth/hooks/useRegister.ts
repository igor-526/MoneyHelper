import { useMutation } from "@tanstack/react-query";
import { useApiClient } from "@/api";
import { register } from "@/features/auth/services/auth";
import type { RegisterInput } from "@/types/api/auth";

/** Регистрация не устанавливает сессию (по спецификации backend), поэтому кэш сессии не трогаем. */
export function useRegister() {
  const api = useApiClient();

  return useMutation({
    mutationFn: (input: RegisterInput) => register(api, input),
    meta: { silent: true },
  });
}
