import { useMutation } from "@tanstack/react-query";
import { useApiClient } from "@/api";
import { changePassword } from "@/features/settings/services/settings";
import type { ChangePasswordInput } from "@/types/api/settings";

/** `meta.silent`: компонент сам привязывает ошибки к полям и подбирает текст под контекст смены пароля. */
export function useChangePassword() {
  const api = useApiClient();

  return useMutation({
    mutationFn: (input: ChangePasswordInput) => changePassword(api, input),
    meta: { silent: true },
  });
}
