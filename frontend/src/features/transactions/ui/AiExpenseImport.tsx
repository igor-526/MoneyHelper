import { Button, Flex, Form, Input, Select } from "antd";
import { useEffect, useState } from "react";
import { ExpenseDialog } from "./ExpenseDialog";
import { ReceiptPhotos } from "./ReceiptPhotos";
import { useUploadFile } from "@/features/files/hooks/useUploadFile";
import {
  emptyDraft,
  type ExpenseDraftState,
  useExpenseDraft,
} from "@/features/transactions/hooks/ExpenseDraftProvider";
import {
  isDefinitiveSubmissionError,
  useCreateExpenseJob,
} from "@/features/transactions/hooks/useExpenseJobs";
import { useToast } from "@/hooks/useToast";
import { categoryOptions } from "@/lib/categories/categoryTree";
import { resolveErrorMessage, toApiError } from "@/lib/errors";
import { isPositiveAmount } from "@/lib/transactions/expenseAmounts";
import type { Category } from "@/types/api/categories";
import type { Currency } from "@/types/api/currencies";
import type { Wallet } from "@/types/api/wallets";
import { MoneyInput } from "@/ui";

interface AiExpenseImportProps {
  wallets: Wallet[];
  categories: Category[];
  currencies: Currency[];
  workspaceCurrencyId: string;
  onClose: () => void;
}

export function AiExpenseImport({
  wallets,
  categories,
  currencies,
  workspaceCurrencyId,
  onClose,
}: AiExpenseImportProps) {
  const { draft, get, update, replace } = useExpenseDraft();
  const {
    walletId,
    categoryIds,
    photos,
    pendingPhotos = [],
    walletAmount,
    autoTopupAmount,
    comment = "",
    upload,
    uploading,
    completed,
  } = draft;
  const [initialCompletion] = useState(completed);
  const uploadingPhotos = pendingPhotos.length > 0;
  const uploadFile = useUploadFile();
  const toast = useToast();
  const actionLabel = upload ? "Повторить отправку" : "Распознать";
  const createJob = useCreateExpenseJob();
  const chosenWallet = wallets.find(({ id }) => id === walletId);
  const currency = currencies.find(({ id }) => id === chosenWallet?.currency_id);
  const workspaceCurrency = chosenWallet?.auto_topup_category_id
    ? currencies.find(({ id }) => id === workspaceCurrencyId && id !== currency?.id)
    : undefined;
  const validAmount =
    !walletAmount || Boolean(currency && isPositiveAmount(walletAmount, currency.decimalPlaces));
  const validTopup =
    !autoTopupAmount ||
    Boolean(
      walletAmount &&
      validAmount &&
      workspaceCurrency &&
      isPositiveAmount(autoTopupAmount, workspaceCurrency.decimalPlaces),
    );

  useEffect(() => {
    if (completed && completed !== initialCompletion) onClose();
  }, [completed, initialCompletion, onClose]);

  function changeInput(input: Partial<ExpenseDraftState>) {
    const current = get();
    const base = current ?? emptyDraft();
    replace(current, { ...base, ...input, upload: undefined, completed: undefined });
  }

  function uploadPhotos(files: File[]) {
    const entries = files.map((file) => ({
      file,
      pending: { key: crypto.randomUUID(), name: file.name },
    }));
    const current = get();
    const base = current ?? emptyDraft();
    if (
      !replace(current, {
        ...base,
        pendingPhotos: [...(base.pendingPhotos ?? []), ...entries.map(({ pending }) => pending)],
        upload: undefined,
        completed: undefined,
      })
    )
      return;
    for (const { file, pending } of entries) {
      void uploadFile
        .mutateAsync(file)
        .then((uploaded) => {
          const latest = get();
          if (!latest?.pendingPhotos?.some(({ key }) => key === pending.key)) return;
          replace(latest, { ...latest, photos: [...latest.photos, uploaded] });
        })
        .catch((error) => {
          toast.error(resolveErrorMessage(toApiError(error)));
        })
        .finally(() => {
          const latest = get();
          if (!latest) return;
          replace(latest, {
            ...latest,
            pendingPhotos: latest.pendingPhotos?.filter(({ key }) => key !== pending.key),
          });
        });
    }
  }

  async function recognize() {
    if (!walletId || !photos.length || uploading || uploadingPhotos || !validAmount || !validTopup)
      return;
    let pending = { ...draft, uploading: true, completed: undefined } satisfies ExpenseDraftState;
    if (!update(pending)) return;
    let snapshot = upload;
    if (!snapshot) {
      snapshot = {
        key: crypto.randomUUID(),
        body: {
          wallet_id: walletId,
          category_ids: categoryIds,
          file_ids: photos.map((photo) => photo.id),
          wallet_amount: walletAmount || undefined,
          ...(autoTopupAmount ? { auto_topup_amount: autoTopupAmount } : {}),
          ...(comment.trim() ? { comment: comment.trim() } : {}),
        },
      };
      const prepared = { ...pending, upload: snapshot };
      if (!replace(pending, prepared)) return;
      pending = prepared;
    }
    try {
      const result = await createJob.mutateAsync(snapshot);
      replace(pending, { ...emptyDraft(), completed: result.job_id });
    } catch (error) {
      replace(pending, {
        ...pending,
        uploading: false,
        upload: isDefinitiveSubmissionError(error) ? undefined : snapshot,
      });
    } finally {
      createJob.reset();
    }
  }

  return (
    <ExpenseDialog title="Распознать расходы с помощью ИИ" onClose={onClose}>
      <Flex vertical gap={16}>
        <Form layout="vertical" disabled={uploading}>
          <Form.Item label="Кошелёк">
            <Select
              aria-label="Кошелёк"
              value={walletId}
              options={wallets.map(({ id, name, currency_id }) => {
                const walletCurrency = currencies.find((item) => item.id === currency_id);
                return {
                  value: id,
                  label: walletCurrency ? `${name} (${walletCurrency.code})` : name,
                };
              })}
              onChange={(walletId) =>
                changeInput({ walletId, walletAmount: "", autoTopupAmount: "" })
              }
            />
          </Form.Item>
          {currency && (
            <Form.Item
              label={`Сумма списания (${currency.code})`}
              htmlFor="ai-expense-wallet-amount"
              validateStatus={validAmount ? undefined : "error"}
            >
              <MoneyInput
                id="ai-expense-wallet-amount"
                value={walletAmount}
                decimalPlaces={currency.decimalPlaces}
                onChange={(walletAmount) => changeInput({ walletAmount })}
              />
            </Form.Item>
          )}
          {workspaceCurrency && (
            <Form.Item
              label={`Эквивалент (${workspaceCurrency.code})`}
              htmlFor="ai-expense-topup-amount"
              validateStatus={validTopup ? undefined : "error"}
              help={!validTopup && !walletAmount ? "Сначала укажите сумму списания." : undefined}
            >
              <MoneyInput
                id="ai-expense-topup-amount"
                value={autoTopupAmount}
                decimalPlaces={workspaceCurrency.decimalPlaces}
                onChange={(autoTopupAmount) => changeInput({ autoTopupAmount })}
              />
            </Form.Item>
          )}
          <Form.Item label="Категории для распознавания">
            <Select
              aria-label="Категории для распознавания"
              mode="multiple"
              allowClear
              showSearch={{ optionFilterProp: "label" }}
              placeholder="Все категории расходов"
              value={categoryIds}
              options={categoryOptions(categories)}
              onChange={(categoryIds) => changeInput({ categoryIds })}
            />
          </Form.Item>
          <Form.Item label="Комментарий для ИИ" extra="Например: «молоко в еду».">
            <Input.TextArea
              aria-label="Комментарий для ИИ"
              maxLength={1000}
              showCount
              autoSize={{ minRows: 2, maxRows: 5 }}
              value={comment}
              onChange={(event) => changeInput({ comment: event.target.value })}
            />
          </Form.Item>
          <ReceiptPhotos
            photos={photos}
            pendingUploads={pendingPhotos}
            disabled={Boolean(uploading)}
            onChange={(photos) => changeInput({ photos })}
            onSelectFiles={uploadPhotos}
          />
        </Form>
        <Button
          block
          type="primary"
          loading={uploading}
          aria-label={actionLabel}
          disabled={!currency || !photos.length || uploadingPhotos || !validAmount || !validTopup}
          onClick={() => void recognize()}
        >
          {actionLabel}
        </Button>
        <Button block onClick={() => update(undefined)} disabled={uploading || uploadingPhotos}>
          Сбросить черновик
        </Button>
      </Flex>
    </ExpenseDialog>
  );
}
