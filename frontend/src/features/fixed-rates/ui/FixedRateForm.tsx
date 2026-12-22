import { Button, Drawer, Form, Input, Modal, Select } from "antd";
import dayjs from "dayjs";
import { useDeleteFixedRate, useSaveFixedRate } from "@/features/fixed-rates/hooks/useFixedRates";
import { useIsMobile } from "@/hooks/useIsMobile";
import { useToast } from "@/hooks/useToast";
import { applyFieldErrors, resolveErrorMessage, toApiError } from "@/lib/errors";
import { formatAmount } from "@/lib/moneyInput";
import type { FixedRate } from "@/types/api/fixed-rates";
import type { Wallet } from "@/types/api/wallets";
import { ConfirmDeleteButton, MoneyInput } from "@/ui";

type Fields = Omit<FixedRate, "id"> & { time: string };

function formDateTime(date: string, time: string, original?: string) {
  const datetime = `${date}T${time.length === 5 ? `${time}:00` : time}`;
  return original?.startsWith(datetime) ? original : datetime;
}
const KNOWN_FIELDS = ["wallet_id", "target_currency_id", "rate", "occurred_at"] as const;

interface Props {
  onClose: () => void;
  entry?: FixedRate;
  wallets: Wallet[];
  currencies: { id: string; code: string }[];
}

export function FixedRateForm({ onClose, entry, wallets, currencies }: Props) {
  const isMobile = useIsMobile();
  const [form] = Form.useForm<Fields>();
  const save = useSaveFixedRate(entry?.id);
  const remove = useDeleteFixedRate();
  const toast = useToast();
  const walletId = Form.useWatch("wallet_id", form) ?? entry?.wallet_id;
  const wallet = wallets.find(({ id }) => id === walletId);
  const sourceCode = currencies.find(({ id }) => id === wallet?.currency_id)?.code;
  const targetOptions = currencies.filter(({ id }) => id !== wallet?.currency_id);
  const initialTimestamp = entry?.occurred_at ?? dayjs().format("YYYY-MM-DDTHH:mm:ss");
  const title = entry ? "Редактировать ручной курс" : "Добавить ручной курс";

  const submit = (fields: Fields) => {
    save.mutate(
      {
        wallet_id: fields.wallet_id,
        target_currency_id: fields.target_currency_id,
        rate: fields.rate,
        occurred_at: formDateTime(fields.occurred_at, fields.time, entry?.occurred_at),
      },
      {
        onSuccess: () => {
          toast.success(entry ? "Курс обновлён" : "Курс добавлен");
          onClose();
        },
        onError: (error) => {
          const apiError = toApiError(error);
          if (apiError.kind === "validation") {
            const { byField, toastMessage } = applyFieldErrors(apiError, KNOWN_FIELDS);
            form.setFields(
              Object.entries(byField).map(([name, errors]) => ({
                name: name as keyof Fields,
                errors,
              })),
            );
            toast.error(toastMessage);
          } else {
            toast.error(resolveErrorMessage(apiError));
          }
        },
      },
    );
  };

  const content = (
    <Form<Fields>
      form={form}
      layout="vertical"
      initialValues={{
        wallet_id: entry?.wallet_id,
        target_currency_id: entry?.target_currency_id,
        rate: entry ? formatAmount(entry.rate, 0) : undefined,
        occurred_at: initialTimestamp.slice(0, 10),
        time: initialTimestamp.slice(11, 19),
      }}
      onFinish={submit}
      disabled={save.isPending || remove.isPending}
    >
      <Form.Item
        name="wallet_id"
        label="Кошелёк"
        rules={[{ required: true, message: "Выберите кошелёк" }]}
      >
        <Select
          options={wallets.map(({ id, name }) => ({ value: id, label: name }))}
          onChange={(id: string) => {
            const source = wallets.find((option) => option.id === id);
            if (source?.currency_id === form.getFieldValue("target_currency_id")) {
              form.setFieldValue("target_currency_id", undefined);
            }
          }}
        />
      </Form.Item>
      <Form.Item
        name="target_currency_id"
        label="Валюта котировки"
        rules={[{ required: true, message: "Выберите валюту котировки" }]}
      >
        <Select
          disabled={!wallet}
          options={targetOptions.map(({ id, code }) => ({ value: id, label: code }))}
        />
      </Form.Item>
      <Form.Item
        name="rate"
        label={sourceCode ? `Курс за 1 ${sourceCode}` : "Курс"}
        rules={[
          { required: true, message: "Введите курс" },
          {
            pattern: /^(?=.*[1-9])\d{0,18}(?:\.\d{0,10})?$/,
            message: "Введите положительный курс (до 18 знаков до запятой и до 10 после)",
          },
        ]}
      >
        <MoneyInput value="" onChange={() => {}} decimalPlaces={10} />
      </Form.Item>
      <Form.Item
        name="occurred_at"
        label="Дата"
        rules={[{ required: true, message: "Укажите дату" }]}
      >
        <Input type="date" />
      </Form.Item>
      <Form.Item name="time" label="Время" rules={[{ required: true, message: "Укажите время" }]}>
        <Input type="time" step={1} />
      </Form.Item>
      <Form.Item style={{ marginBottom: 0 }}>
        <Button type="primary" htmlType="submit" block loading={save.isPending}>
          {entry ? "Сохранить" : "Добавить"}
        </Button>
      </Form.Item>
      {entry && (
        <Form.Item style={{ marginTop: 12, marginBottom: 0 }}>
          <ConfirmDeleteButton
            title="Удалить ручной курс?"
            loading={remove.isPending}
            onConfirm={() =>
              remove.mutate(entry.id, {
                onSuccess: () => {
                  toast.success("Курс удалён");
                  onClose();
                },
              })
            }
          />
        </Form.Item>
      )}
    </Form>
  );

  return isMobile ? (
    <Drawer placement="bottom" size="85dvh" open onClose={onClose} title={title}>
      {content}
    </Drawer>
  ) : (
    <Modal open onCancel={onClose} footer={null} title={title}>
      {content}
    </Modal>
  );
}
