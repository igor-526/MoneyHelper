import { Button, Drawer, Form, Modal, Select, Typography } from "antd";
import { CategorySelect } from "@/features/categories/CategorySelect";
import { useCategories } from "@/features/categories/useCategories";
import { useCurrentWorkspace } from "@/features/workspaces/useCurrentWorkspace";
import { applyFieldErrors, resolveErrorMessage, toApiError } from "@/shared/errors";
import { useCurrencies, useIsMobile, useToast } from "@/shared/ui";
import type { Wallet } from "./Wallet";
import { useAvailableWallets } from "./useAvailableWallets";
import { type AttachWalletValues, useAttachWallet } from "./useAttachWallet";

interface AttachWalletFormProps {
  onClose: () => void;
  onAttached?: (wallet: Wallet) => void;
}

export function AttachWalletForm({ onClose, onAttached }: AttachWalletFormProps) {
  const [form] = Form.useForm<AttachWalletValues>();
  const walletId = Form.useWatch("wallet_id", form);
  const walletsQuery = useAvailableWallets(true);
  const { data: currencies = [] } = useCurrencies();
  const workspace = useCurrentWorkspace();
  const wallet = walletsQuery.data?.find(({ id }) => id === walletId);
  const foreign = Boolean(wallet && workspace && wallet.currency_id !== workspace.currency_id);
  const categoriesQuery = useCategories("income", foreign);
  const attachWallet = useAttachWallet();
  const isMobile = useIsMobile();
  const toast = useToast();

  const submit = (values: AttachWalletValues) => {
    attachWallet.mutate(foreign ? values : { wallet_id: values.wallet_id }, {
      onSuccess: (attached) => {
        toast.success("Кошелёк подключён");
        onAttached?.(attached);
        onClose();
      },
      onError: (error) => {
        const apiError = toApiError(error);
        if (apiError.kind === "validation") {
          const { byField, toastMessage } = applyFieldErrors(apiError, [
            "wallet_id",
            "auto_topup_category_id",
          ]);
          form.setFields(
            Object.entries(byField).map(([name, errors]) => ({
              name: name as keyof AttachWalletValues,
              errors,
            })),
          );
          toast.error(toastMessage);
        } else {
          toast.error(resolveErrorMessage(apiError));
        }
      },
    });
  };

  const content = (
    <Form form={form} layout="vertical" onFinish={submit} disabled={attachWallet.isPending}>
      <Typography.Paragraph>
        Подключите кошелёк из другого своего воркспейса с такой же основной валютой. Пополнения и
        ручные фиксации курса общие, расходы и категории остаются в своём воркспейсе.
      </Typography.Paragraph>
      <Form.Item
        name="wallet_id"
        label="Кошелёк"
        rules={[{ required: true, message: "Выберите кошелёк" }]}
      >
        <Select
          showSearch={{ optionFilterProp: "label" }}
          loading={walletsQuery.isFetching}
          options={(walletsQuery.data ?? []).map((candidate) => ({
            value: candidate.id,
            label: `${candidate.name} (${currencies.find(({ id }) => id === candidate.currency_id)?.code ?? "…"})`,
          }))}
          onChange={() => form.setFieldValue("auto_topup_category_id", undefined)}
          notFoundContent={
            walletsQuery.isError ? "Не удалось загрузить кошельки" : "Нет доступных кошельков"
          }
        />
      </Form.Item>
      {walletsQuery.isError ? (
        <Button onClick={() => void walletsQuery.refetch()}>Повторить загрузку</Button>
      ) : null}
      {foreign ? (
        <Form.Item
          name="auto_topup_category_id"
          label="Категория автопополнения"
          extra="Необязательно. Используется только в текущем воркспейсе."
          preserve={false}
        >
          <CategorySelect categories={categoriesQuery.data ?? []} allowClear />
        </Form.Item>
      ) : null}
      <Button
        type="primary"
        htmlType="submit"
        block
        loading={attachWallet.isPending}
        disabled={walletsQuery.isError || !wallet}
      >
        Подключить
      </Button>
    </Form>
  );

  const title = "Подключить существующий кошелёк";
  return isMobile ? (
    <Drawer placement="bottom" size="80vh" open onClose={onClose} title={title}>
      {content}
    </Drawer>
  ) : (
    <Modal open onCancel={onClose} footer={null} title={title} destroyOnHidden>
      {content}
    </Modal>
  );
}
