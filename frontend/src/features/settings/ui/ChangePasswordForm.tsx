import { Button, Form, Input, Modal } from "antd";
import { useState } from "react";
import { useChangePassword } from "@/features/settings/hooks/useChangePassword";
import { useToast } from "@/hooks/useToast";
import { applyFieldErrors, resolveErrorMessage, toApiError } from "@/lib/errors";

interface ChangePasswordFormValues {
  current_password: string;
  new_password: string;
}

const KNOWN_FIELDS = ["current_password", "new_password"] as const;

export function ChangePasswordForm() {
  const [open, setOpen] = useState(false);
  const [form] = Form.useForm<ChangePasswordFormValues>();
  const changePassword = useChangePassword();
  const toast = useToast();

  const handleSubmit = (values: ChangePasswordFormValues) => {
    changePassword.mutate(values, {
      onSuccess: () => {
        toast.success("Пароль изменён");
        setOpen(false);
      },
      onError: (submitError) => {
        const apiError = toApiError(submitError);

        if (apiError.kind === "validation") {
          const { byField, toastMessage } = applyFieldErrors(apiError, KNOWN_FIELDS);
          for (const [name, errors] of Object.entries(byField)) {
            form.setFields([{ name: name as keyof ChangePasswordFormValues, errors }]);
          }
          toast.error(toastMessage);
          return;
        }
        if (apiError.kind === "unauthorized") {
          form.setFields([{ name: "current_password", errors: ["Текущий пароль указан неверно"] }]);
          return;
        }
        toast.error(resolveErrorMessage(apiError));
      },
    });
  };

  return (
    <>
      <Button block onClick={() => setOpen(true)}>
        Сменить пароль
      </Button>
      <Modal
        title="Смена пароля"
        open={open}
        onCancel={() => setOpen(false)}
        footer={null}
        destroyOnHidden
        closable={!changePassword.isPending}
        keyboard={!changePassword.isPending}
        mask={{ closable: !changePassword.isPending }}
      >
        <Form
          form={form}
          layout="vertical"
          onFinish={handleSubmit}
          disabled={changePassword.isPending}
          clearOnDestroy
        >
          <Form.Item
            name="current_password"
            label="Текущий пароль"
            rules={[{ required: true, message: "Введите текущий пароль" }]}
          >
            <Input.Password autoComplete="current-password" />
          </Form.Item>
          <Form.Item
            name="new_password"
            label="Новый пароль"
            extra="Не менее 8 символов"
            rules={[{ required: true, min: 8, message: "Пароль должен быть не короче 8 символов" }]}
          >
            <Input.Password autoComplete="new-password" />
          </Form.Item>
          <Form.Item style={{ marginBottom: 0 }}>
            <Button type="primary" htmlType="submit" loading={changePassword.isPending}>
              Сменить пароль
            </Button>
          </Form.Item>
        </Form>
      </Modal>
    </>
  );
}
