import { Button, Modal } from "antd";
import { useState } from "react";
import { useLogout } from "@/features/settings/hooks/useLogout";
import { Icon } from "@/ui";

/**
 * Не переходит на `/login` сама: `useLogout` очищает кэш сессии, а `RequireAuth` (уже подписан на неё)
 * реагирует на это сам — тот же источник истины, что и для `GuestOnly`/`LoginPage` (см. design.md), иначе
 * навигация здесь гонялась бы с реактивным редиректом `RequireAuth` за тем, что окажется в `state.from`.
 */
export function LogoutButton() {
  const [confirming, setConfirming] = useState(false);
  const logout = useLogout();

  return (
    <>
      <Button block danger icon={<Icon name="log-out" />} onClick={() => setConfirming(true)}>
        Выйти
      </Button>
      <Modal
        open={confirming}
        title="Выйти из аккаунта?"
        okText="Выйти"
        cancelText="Отмена"
        okButtonProps={{ danger: true }}
        cancelButtonProps={{ disabled: logout.isPending }}
        closable={!logout.isPending}
        keyboard={!logout.isPending}
        mask={{ closable: !logout.isPending }}
        confirmLoading={logout.isPending}
        onOk={() => logout.mutate()}
        onCancel={() => setConfirming(false)}
      />
    </>
  );
}
