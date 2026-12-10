import { Button, Flex, Form, Select } from "antd";
import { useEffect, useState } from "react";
import type { Category } from "@/features/categories/Category";
import { categoryOptions } from "@/features/categories/categoryTree";
import type { Wallet } from "@/features/wallets/Wallet";
import { WalletSelect } from "@/features/wallets/WalletSelect";
import { type Currency, MoneyInput, useToast } from "@/shared/ui";
import { isDefinitiveSubmissionError, useCreateExpenseJob } from "./aiExpenseApi";
import { ExpenseDialog } from "./ExpenseDialog";
import { emptyDraft, type ExpenseDraftState, useExpenseDraft } from "./ExpenseDraftProvider";
import { isPositiveAmount } from "./expenseAmounts";
import { readPhoto, ReceiptPhotos } from "./ReceiptPhotos";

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
  const { draft, update, replace } = useExpenseDraft();
  const {
    walletId,
    categoryIds,
    photos,
    walletAmount,
    autoTopupAmount,
    upload,
    uploading,
    completed,
  } = draft;
  const [initialCompletion] = useState(completed);
  const actionLabel = upload ? "Повторить отправку" : "Распознать";
  const createJob = useCreateExpenseJob();
  const toast = useToast();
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
    update({ ...draft, ...input, upload: undefined, completed: undefined });
  }

  async function recognize() {
    if (!walletId || !photos.length || uploading || !validAmount || !validTopup) return;
    let pending = { ...draft, uploading: true, completed: undefined } satisfies ExpenseDraftState;
    if (!update(pending)) return;
    let snapshot = upload;
    if (!snapshot) {
      try {
        snapshot = {
          key: crypto.randomUUID(),
          body: {
            wallet_id: walletId,
            category_ids: categoryIds,
            images: await Promise.all(photos.map(({ file }) => readPhoto(file))),
            wallet_amount: walletAmount || undefined,
            ...(autoTopupAmount ? { auto_topup_amount: autoTopupAmount } : {}),
          },
        };
      } catch {
        if (replace(pending, { ...pending, uploading: false })) {
          toast.error("Не удалось прочитать изображение");
        }
        return;
      }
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
            <WalletSelect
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
          <ReceiptPhotos
            photos={photos}
            disabled={Boolean(uploading)}
            onChange={(photos) => changeInput({ photos })}
          />
        </Form>
        <Button
          block
          type="primary"
          loading={uploading}
          aria-label={actionLabel}
          disabled={!currency || !photos.length || !validAmount || !validTopup}
          onClick={() => void recognize()}
        >
          {actionLabel}
        </Button>
        <Button block onClick={() => update(undefined)} disabled={uploading}>
          Сбросить черновик
        </Button>
      </Flex>
    </ExpenseDialog>
  );
}
