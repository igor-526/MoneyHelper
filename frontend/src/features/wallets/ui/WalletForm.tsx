import { Button, Checkbox, Drawer, Form, Input, Modal, Typography } from "antd";
import { useEffect } from "react";
import { useCategories } from "@/features/categories/hooks/useCategories";
import { CategorySelect } from "@/features/categories/ui/CategorySelect";
import { useCurrencies } from "@/features/currencies/hooks/useCurrencies";
import { CurrencyPicker } from "@/features/currencies/ui/CurrencyPicker";
import { useCreateWallet } from "@/features/wallets/hooks/useCreateWallet";
import { useUpdateWallet } from "@/features/wallets/hooks/useUpdateWallet";
import { useCurrentWorkspace } from "@/features/workspaces/hooks/useCurrentWorkspace";
import { useIsMobile } from "@/hooks/useIsMobile";
import { useToast } from "@/hooks/useToast";
import { applyFieldErrors, resolveErrorMessage, toApiError } from "@/lib/errors";
import type { Wallet, WalletFormValues } from "@/types/api/wallets";
import { IconPicker } from "@/ui";

export interface WalletFormProps {
  open: boolean;
  onClose: () => void;
  onSaved?: (wallet: Wallet) => void;
  /** `undefined` — форма создания; заданный `Wallet` — форма редактирования, поля предзаполняются его значениями. */
  wallet?: Wallet;
}

interface WalletFormFields extends WalletFormValues {
  auto_topup_enabled?: boolean;
}

const KNOWN_FIELDS = ["name", "icon", "currency_id", "auto_topup_category_id"] as const;

/** Один компонент для создания и редактирования кошелька (design.md, раздел «WalletForm»). */
export function WalletForm({ open, onClose, wallet, onSaved }: WalletFormProps) {
  const [form] = Form.useForm<WalletFormFields>();
  const isMobile = useIsMobile();
  const toast = useToast();
  const createWallet = useCreateWallet();
  const updateWallet = useUpdateWallet();
  const mutation = wallet ? updateWallet : createWallet;
  const workspace = useCurrentWorkspace();
  const currencyId = Form.useWatch("currency_id", form);
  const autoTopupEnabled = Form.useWatch("auto_topup_enabled", form);
  const canEnableAutoTopup = Boolean(
    workspace && currencyId && currencyId !== workspace.currency_id,
  );
  const { data: currencies = [] } = useCurrencies();
  const workspaceCurrency = currencies.find((currency) => currency.id === workspace?.currency_id);

  const { data: categories = [] } = useCategories(
    "income",
    open &&
      (Boolean(wallet?.auto_topup_category_id) ||
        (Boolean(autoTopupEnabled) && canEnableAutoTopup)),
  );
  const autoTopupCategory = categories.find(({ id }) => id === wallet?.auto_topup_category_id);

  useEffect(() => {
    if (!open) return;
    if (wallet) {
      form.setFieldsValue({
        name: wallet.name,
        icon: wallet.icon,
        currency_id: wallet.currency_id,
      });
    } else {
      form.resetFields();
    }
  }, [open, wallet, form]);

  const handleSubmit = ({
    auto_topup_enabled,
    auto_topup_category_id,
    ...values
  }: WalletFormFields) => {
    const onError = (submitError: unknown) => {
      const apiError = toApiError(submitError);

      if (apiError.kind === "validation") {
        const { byField, toastMessage } = applyFieldErrors(apiError, KNOWN_FIELDS);
        for (const [name, errors] of Object.entries(byField)) {
          form.setFields([{ name: name as keyof WalletFormValues, errors }]);
        }
        toast.error(toastMessage);
        return;
      }
      if (apiError.kind === "conflict") {
        form.setFields([{ name: "currency_id", errors: [resolveErrorMessage(apiError)] }]);
      }
      toast.error(resolveErrorMessage(apiError));
    };

    const onSuccess = (saved: Wallet) => {
      toast.success(wallet ? "Кошелёк обновлён" : "Кошелёк создан");
      onSaved?.(saved);
      onClose();
    };

    if (wallet) {
      updateWallet.mutate({ id: wallet.id, values }, { onSuccess, onError });
    } else {
      createWallet.mutate(
        auto_topup_enabled && canEnableAutoTopup ? { ...values, auto_topup_category_id } : values,
        { onSuccess, onError },
      );
    }
  };

  const title = wallet ? "Редактировать кошелёк" : "Создать кошелёк";
  const content = (
    <Form form={form} layout="vertical" onFinish={handleSubmit} disabled={mutation.isPending}>
      {(wallet?.workspace_count ?? 1) > 1 ? (
        <Typography.Paragraph>
          Название, иконка и валюта общие: изменения будут видны во всех подключённых воркспейсах.
          Категория автопополнения относится только к текущему воркспейсу.
        </Typography.Paragraph>
      ) : null}
      <Form.Item
        name="name"
        label="Название"
        rules={[{ required: true, message: "Введите название" }]}
      >
        <Input maxLength={100} />
      </Form.Item>
      <Form.Item
        name="icon"
        label="Иконка"
        rules={[{ required: true, message: "Выберите иконку" }]}
      >
        {/* `value`/`onChange` — заглушка для типов; Form.Item подставляет настоящие через cloneElement. */}
        <IconPicker value={undefined} onChange={() => {}} />
      </Form.Item>
      <Form.Item
        name="currency_id"
        label="Валюта"
        rules={[{ required: true, message: "Выберите валюту" }]}
      >
        <CurrencyPicker
          value={undefined}
          onChange={(id) => {
            if (id === workspace?.currency_id) form.setFieldValue("auto_topup_enabled", false);
          }}
          disabled={Boolean(wallet?.auto_topup_category_id)}
        />
      </Form.Item>
      {wallet ? (
        wallet.auto_topup_category_id ? (
          <>
            <Typography.Paragraph>Автопополнение при расходе включено</Typography.Paragraph>
            {workspaceCurrency ? (
              <Typography.Paragraph>
                Валюта пополнения: {workspaceCurrency.code}
              </Typography.Paragraph>
            ) : null}
            {autoTopupCategory ? (
              <Typography.Paragraph>
                Категория автопополнения: {autoTopupCategory.name}
              </Typography.Paragraph>
            ) : null}
          </>
        ) : null
      ) : (
        <>
          <Form.Item name="auto_topup_enabled" valuePropName="checked" preserve={false}>
            <Checkbox disabled={!canEnableAutoTopup}>Автопополнение при расходе</Checkbox>
          </Form.Item>
          {autoTopupEnabled && canEnableAutoTopup ? (
            <Form.Item
              extra={workspaceCurrency ? `Валюта пополнения: ${workspaceCurrency.code}` : undefined}
              name="auto_topup_category_id"
              label="Категория автопополнения"
              preserve={false}
              rules={[{ required: true, message: "Выберите категорию дохода" }]}
            >
              <CategorySelect categories={categories} />
            </Form.Item>
          ) : null}
        </>
      )}
      <Form.Item style={{ marginBottom: 0 }}>
        <Button type="primary" htmlType="submit" block loading={mutation.isPending}>
          {wallet ? "Сохранить" : "Создать"}
        </Button>
      </Form.Item>
    </Form>
  );

  return isMobile ? (
    <Drawer placement="bottom" size="80vh" open={open} onClose={onClose} title={title}>
      {content}
    </Drawer>
  ) : (
    <Modal open={open} onCancel={onClose} footer={null} width={960} title={title} destroyOnHidden>
      {content}
    </Modal>
  );
}
