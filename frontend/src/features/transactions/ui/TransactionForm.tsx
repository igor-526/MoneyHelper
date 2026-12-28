import { Button, Checkbox, Drawer, Form, Input, Modal, Select } from "antd";
import dayjs, { type Dayjs } from "dayjs";
import { useEffect, useState } from "react";
import { ExpensePositionsEditor } from "./ExpensePositionsEditor";
import { useCategories } from "@/features/categories/hooks/useCategories";
import { CategorySelect } from "@/features/categories/ui/CategorySelect";
import { useCurrencies } from "@/features/currencies/hooks/useCurrencies";
import { FileAttachmentsField } from "@/features/files/ui/FileAttachmentsField";
import { useTags } from "@/features/tags/hooks/useTags";
import { TagInput, validateTags } from "@/features/tags/ui/TagInput";
import { useCreateTransaction } from "@/features/transactions/hooks/useCreateTransaction";
import { useDeleteTransaction } from "@/features/transactions/hooks/useDeleteTransaction";
import { useUpdateTransaction } from "@/features/transactions/hooks/useUpdateTransaction";
import { useWallets } from "@/features/wallets/hooks/useWallets";
import { useCurrentWorkspace } from "@/features/workspaces/hooks/useCurrentWorkspace";
import { useIsMobile } from "@/hooks/useIsMobile";
import { useToast } from "@/hooks/useToast";
import {
  applyFieldErrors,
  resolveErrorMessage,
  toApiError,
  VALIDATION_MESSAGE,
} from "@/lib/errors";
import {
  buildPositions,
  changePositionCurrency,
  collectPositionErrors,
  savedPositionToDraft,
  type PositionDraft,
  type PositionErrors,
} from "@/lib/transactions/expensePositions";
import { formatAmount } from "@/lib/moneyInput";
import { toOccurredAt } from "@/lib/occurredAt";
import type { FileAttachment } from "@/types/api/files";
import type { Transaction, TransactionFormValues } from "@/types/api/transactions";
import { AddAnotherCheckbox, ConfirmDeleteButton, MoneyInput, DayPicker } from "@/ui";

export interface TransactionFormProps {
  open: boolean;
  onClose: () => void;
  /** `undefined` — форма создания; заданная `Transaction` — форма редактирования. */
  transaction?: Transaction;
}

/** Внутренние поля antd Form: `occurred_at` — Dayjs (не строка). */
interface TransactionFormFields {
  add_another?: boolean;
  wallet_id: string;
  category_id: string;
  amount: string;
  auto_topup_amount?: string;
  occurred_at?: Dayjs;
  comment?: string;
  tags?: string[];
  exclude_from_analytics?: boolean;
  files?: FileAttachment[];
  positions?: PositionDraft[];
  positionErrors?: PositionErrors;
}

const KNOWN_FIELDS = [
  "wallet_id",
  "category_id",
  "amount",
  "auto_topup_amount",
  "occurred_at",
  "comment",
  "tags",
  "exclude_from_analytics",
] as const;

/** Один компонент для создания и редактирования расхода: валюта — валюта кошелька, не выбирается. */
export function TransactionForm({ open, onClose, transaction }: TransactionFormProps) {
  const [form] = Form.useForm<TransactionFormFields>();
  const [isUploadingFiles, setIsUploadingFiles] = useState(false);
  const [attachmentsResetCount, setAttachmentsResetCount] = useState(0);
  const isMobile = useIsMobile();
  const toast = useToast();

  const { data: wallets = [] } = useWallets();
  const { data: categories = [] } = useCategories("expense");
  const { data: currencies = [] } = useCurrencies();
  const { data: tagSuggestions = [] } = useTags(undefined, open);

  const createTransaction = useCreateTransaction();
  const updateTransaction = useUpdateTransaction();
  const deleteMutation = useDeleteTransaction();
  const mutation = transaction ? updateTransaction : createTransaction;

  const walletId = Form.useWatch("wallet_id", form);
  const positionErrors = Form.useWatch("positionErrors", { form, preserve: true });
  const workspace = useCurrentWorkspace();
  const selectedWallet = wallets.find((wallet) => wallet.id === walletId);
  const walletCurrency = currencies.find((currency) => currency.id === selectedWallet?.currency_id);
  const workspaceCurrency = currencies.find((currency) => currency.id === workspace?.currency_id);
  const canAutoTopup = Boolean(selectedWallet?.auto_topup_category_id);
  const editingWithoutWallet = Boolean(transaction && !selectedWallet);

  useEffect(() => {
    if (!open) return;
    form.setFieldValue("add_another", false);
    form.setFieldsValue({
      wallet_id: transaction?.wallet_id,
      category_id: transaction?.category_id,
      amount: formatAmount(transaction?.legs[0]?.amount ?? ""),
      auto_topup_amount: formatAmount(transaction?.auto_topup_amount ?? ""),
      occurred_at: dayjs(transaction?.occurred_at),
      comment: transaction?.comment ?? undefined,
      tags: transaction?.tags ?? [],
      exclude_from_analytics: transaction?.exclude_from_analytics ?? false,
      files: transaction?.files ?? [],
      positions: (transaction?.positions ?? []).map(savedPositionToDraft),
      positionErrors: undefined,
    });
  }, [open, transaction, form]);

  const validatePositions = (rows = form.getFieldValue("positions") ?? []) => {
    const result = buildPositions(rows, walletCurrency?.decimalPlaces ?? 8);
    form.setFieldValue("positionErrors", result.errors);
    return result;
  };

  const changeWallet = (nextWalletId: string) => {
    form.setFieldValue("auto_topup_amount", undefined);
    const previousCurrencyId = selectedWallet?.currency_id ?? transaction?.legs[0]?.currency_id;
    const nextCurrencyId = wallets.find((wallet) => wallet.id === nextWalletId)?.currency_id;
    if (previousCurrencyId && nextCurrencyId && previousCurrencyId !== nextCurrencyId) {
      const previousCode = currencies.find((currency) => currency.id === previousCurrencyId)?.code;
      const rows = form.getFieldValue("positions") ?? [];
      form.setFieldsValue({
        positions: changePositionCurrency(rows, previousCode),
        positionErrors: undefined,
      });
    }
  };

  const handleSubmit = (fields: TransactionFormFields) => {
    if (editingWithoutWallet || isUploadingFiles) return;

    const { positions, errors, submittedKeys } = validatePositions(fields.positions);
    if (errors) {
      toast.error(VALIDATION_MESSAGE);
      return;
    }
    if (positions.length && !walletCurrency) {
      toast.error("Валюта кошелька недоступна");
      return;
    }

    const payload: TransactionFormValues = {
      wallet_id: fields.wallet_id,
      category_id: fields.category_id,
      amount: formatAmount(fields.amount, Math.min(walletCurrency?.decimalPlaces ?? 2, 2)),
      ...(canAutoTopup && fields.auto_topup_amount
        ? {
            auto_topup_amount: formatAmount(
              fields.auto_topup_amount,
              Math.min(workspaceCurrency?.decimalPlaces ?? 2, 2),
            ),
          }
        : {}),
      occurred_at: fields.occurred_at && toOccurredAt(fields.occurred_at, transaction?.occurred_at),
      comment: fields.comment,
      tags: fields.tags ?? [],
      exclude_from_analytics: fields.exclude_from_analytics ?? false,
      file_ids: (fields.files ?? []).map((file) => file.id),
      positions,
    };

    const onError = (submitError: unknown) => {
      const apiError = toApiError(submitError);

      if (apiError.kind === "validation") {
        const positionValidation = collectPositionErrors(
          apiError.fieldErrors,
          "positions",
          submittedKeys,
        );
        form.setFieldValue("positionErrors", positionValidation.errors);
        const { byField, toastMessage } = applyFieldErrors(apiError, [
          ...KNOWN_FIELDS,
          ...positionValidation.handled,
        ]);
        for (const name of KNOWN_FIELDS) {
          if (byField[name]) form.setFields([{ name, errors: byField[name] }]);
        }
        toast.error(toastMessage);
        return;
      }
      toast.error(resolveErrorMessage(apiError));
    };

    const onSuccess = () => {
      toast.success(transaction ? "Расход обновлён" : "Расход создан");
      if (!transaction && fields.add_another) {
        form.setFieldsValue({
          amount: "",
          auto_topup_amount: "",
          comment: undefined,
          tags: [],
          files: [],
          positions: [],
          positionErrors: undefined,
        });
        setIsUploadingFiles(false);
        setAttachmentsResetCount((count) => count + 1);
        return;
      }
      onClose();
    };

    if (transaction) {
      updateTransaction.mutate({ id: transaction.id, values: payload }, { onSuccess, onError });
    } else {
      createTransaction.mutate(payload, { onSuccess, onError });
    }
  };

  const handleDelete = (id: string) => {
    deleteMutation.mutate(id, { onSuccess: onClose });
  };

  const title = transaction ? "Редактировать расход" : "Создать расход";
  const content = (
    <Form
      form={form}
      layout="vertical"
      onFinish={handleSubmit}
      onFinishFailed={() => validatePositions()}
      disabled={mutation.isPending}
    >
      <Form.Item
        name="wallet_id"
        label="Кошелёк"
        rules={[{ required: true, message: "Выберите кошелёк" }]}
      >
        <Select
          options={wallets.map((wallet) => ({ value: wallet.id, label: wallet.name }))}
          onChange={changeWallet}
        />
      </Form.Item>
      <Form.Item
        name="category_id"
        label="Категория"
        rules={[{ required: true, message: "Выберите категорию" }]}
      >
        <CategorySelect categories={categories} />
      </Form.Item>
      <Form.Item
        name="amount"
        label={walletCurrency ? `Сумма (${walletCurrency.code})` : "Сумма"}
        rules={[{ required: true, message: "Введите сумму" }]}
      >
        <MoneyInput value="" onChange={() => {}} decimalPlaces={walletCurrency?.decimalPlaces} />
      </Form.Item>
      {canAutoTopup ? (
        <Form.Item
          name="auto_topup_amount"
          label={
            workspaceCurrency ? `Сумма списания (${workspaceCurrency.code})` : "Сумма списания"
          }
          rules={[
            {
              validator: (_, value: string | undefined) =>
                !value || /[1-9]/.test(value)
                  ? Promise.resolve()
                  : Promise.reject(new Error("Введите сумму больше нуля")),
            },
          ]}
        >
          <MoneyInput
            value=""
            onChange={() => {}}
            decimalPlaces={workspaceCurrency?.decimalPlaces}
          />
        </Form.Item>
      ) : null}
      <Form.Item name="occurred_at" label="Дата">
        <DayPicker />
      </Form.Item>
      <Form.Item
        name="comment"
        label="Комментарий"
        rules={[{ max: 1000, message: "Не более 1000 символов" }]}
      >
        <Input.TextArea rows={2} maxLength={1000} showCount />
      </Form.Item>
      <Form.Item name="positions">
        <ExpensePositionsEditor
          key={`${open}-${transaction?.id ?? "new"}-${attachmentsResetCount}`}
          currency={walletCurrency}
          errors={positionErrors}
          disabled={mutation.isPending}
          onChange={() => form.setFieldValue("positionErrors", undefined)}
        />
      </Form.Item>
      <Form.Item
        name="tags"
        label="Теги"
        rules={[
          {
            validator: (_, value: string[] | undefined) => {
              const error = validateTags(value);
              return error ? Promise.reject(new Error(error)) : Promise.resolve();
            },
          },
        ]}
      >
        <TagInput suggestions={tagSuggestions} disabled={mutation.isPending} />
      </Form.Item>
      <Form.Item name="files" label="Вложения" valuePropName="files">
        <FileAttachmentsField
          key={`${open ? "open" : "closed"}-${transaction?.id ?? "new"}-${attachmentsResetCount}`}
          onUploadingChange={setIsUploadingFiles}
          disabled={mutation.isPending}
        />
      </Form.Item>
      <Form.Item name="exclude_from_analytics" valuePropName="checked">
        <Checkbox style={{ minHeight: 44, alignItems: "center" }}>
          Не участвует в аналитике
        </Checkbox>
      </Form.Item>
      {transaction ? null : <AddAnotherCheckbox />}
      <Form.Item style={{ marginBottom: 0 }}>
        <Button
          type="primary"
          htmlType="submit"
          block
          disabled={editingWithoutWallet || isUploadingFiles}
          loading={mutation.isPending}
        >
          {transaction ? "Сохранить" : "Создать"}
        </Button>
      </Form.Item>
      {transaction ? (
        <Form.Item style={{ marginTop: 12, marginBottom: 0 }}>
          <ConfirmDeleteButton
            title="Удалить расход?"
            loading={deleteMutation.isPending}
            onConfirm={() => handleDelete(transaction.id)}
          />
        </Form.Item>
      ) : null}
    </Form>
  );

  return isMobile ? (
    <Drawer placement="bottom" size="80dvh" open={open} onClose={onClose} title={title}>
      {content}
    </Drawer>
  ) : (
    <Modal open={open} onCancel={onClose} footer={null} width={960} title={title} destroyOnHidden>
      {content}
    </Modal>
  );
}
