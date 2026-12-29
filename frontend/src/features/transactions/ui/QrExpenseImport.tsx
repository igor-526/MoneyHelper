import { Button, Form, Input, Select, Typography } from "antd";
import { useId, useRef, useState } from "react";
import { ExpenseDialog } from "./ExpenseDialog";
import {
  isDefinitiveSubmissionError,
  useCreateQrExpenseJob,
} from "@/features/transactions/hooks/useExpenseJobs";
import { useToast } from "@/hooks/useToast";
import { categoryOptions } from "@/lib/categories/categoryTree";
import { amountToUnits, isPositiveAmount, unitsToAmount } from "@/lib/transactions/expenseAmounts";
import type { Category } from "@/types/api/categories";
import type { Currency } from "@/types/api/currencies";
import type { QrExpensePreviewRequest, QrReceipt } from "@/types/api/expenseJobs";
import type { Wallet } from "@/types/api/wallets";
import { MoneyInput } from "@/ui";

interface Props {
  qrraw: string;
  receipt: QrReceipt;
  wallets: Wallet[];
  categories: Category[];
  currencies: Currency[];
  onClose: () => void;
}

function formatReceiptTime(localTime: string) {
  const [date = "", time = ""] = localTime.split("T");
  return `${date.split("-").reverse().join(".")} ${time}`;
}

export function QrExpenseImport({
  qrraw,
  receipt,
  wallets,
  categories,
  currencies,
  onClose,
}: Props) {
  const prefix = useId();
  const [walletId, setWalletId] = useState<string>();
  const [walletAmount, setWalletAmount] = useState("");
  const [categoryIds, setCategoryIds] = useState<string[]>([]);
  const [comment, setComment] = useState("");
  const [key, setKey] = useState<string>();
  const submitting = useRef(false);
  const create = useCreateQrExpenseJob();
  const toast = useToast();
  const wallet = wallets.find(({ id }) => id === walletId);
  const currency = currencies.find(({ id }) => id === wallet?.currency_id);
  const foreignCurrency = currency?.code === "RUB" ? undefined : currency;
  const validAmount =
    !foreignCurrency || isPositiveAmount(walletAmount, foreignCurrency.decimalPlaces);

  async function submit() {
    if (!wallet || !currency || !validAmount || submitting.current) return;
    submitting.current = true;
    const submissionKey = key ?? crypto.randomUUID();
    setKey(submissionKey);
    const body: QrExpensePreviewRequest = {
      qrraw,
      wallet_id: wallet.id,
      ...(categoryIds.length ? { category_ids: categoryIds } : {}),
      ...(foreignCurrency
        ? {
            wallet_amount: unitsToAmount(
              amountToUnits(walletAmount, currency.decimalPlaces),
              currency.decimalPlaces,
            ),
          }
        : {}),
      ...(comment.trim() ? { comment: comment.trim() } : {}),
    };
    try {
      await create.mutateAsync({ key: submissionKey, body });
      toast.success("QR-задание добавлено");
      onClose();
    } catch (error) {
      if (isDefinitiveSubmissionError(error)) setKey(undefined);
    } finally {
      submitting.current = false;
    }
  }

  return (
    <ExpenseDialog
      title="Импорт чека QR (Россия)"
      onClose={() => {
        if (!submitting.current) onClose();
      }}
    >
      <Form layout="vertical" disabled={create.isPending} onFinish={() => void submit()}>
        <Typography.Paragraph>
          Дата и время чека: {formatReceiptTime(receipt.receipt_at)}
          <br />
          Итог чека: {receipt.receipt_total} {receipt.currency}
        </Typography.Paragraph>
        <Form.Item label="Кошелёк" htmlFor={`${prefix}-wallet`} required>
          <Select
            id={`${prefix}-wallet`}
            aria-label="Кошелёк"
            value={walletId}
            options={wallets.map(({ id, name, currency_id }) => {
              const code = currencies.find((currency) => currency.id === currency_id)?.code;
              return { value: id, label: code ? `${name} (${code})` : name };
            })}
            onChange={(id) => {
              setWalletId(id);
              setWalletAmount("");
              setKey(undefined);
            }}
          />
        </Form.Item>
        {foreignCurrency && (
          <Form.Item
            label={`Сумма списания (${foreignCurrency.code})`}
            htmlFor={`${prefix}-amount`}
            required
            validateStatus={walletAmount && !validAmount ? "error" : undefined}
          >
            <MoneyInput
              id={`${prefix}-amount`}
              value={walletAmount}
              decimalPlaces={foreignCurrency.decimalPlaces}
              onChange={(amount) => {
                setWalletAmount(amount);
                setKey(undefined);
              }}
            />
          </Form.Item>
        )}
        <Form.Item label="Категории для распознавания" htmlFor={`${prefix}-categories`}>
          <Select
            id={`${prefix}-categories`}
            aria-label="Категории для распознавания"
            mode="multiple"
            allowClear
            showSearch={{ optionFilterProp: "label" }}
            placeholder="Все категории расходов"
            value={categoryIds}
            options={categoryOptions(categories)}
            onChange={(ids) => {
              setCategoryIds(ids);
              setKey(undefined);
            }}
          />
        </Form.Item>
        <Form.Item label="Комментарий для ИИ" htmlFor={`${prefix}-comment`}>
          <Input.TextArea
            id={`${prefix}-comment`}
            maxLength={1000}
            autoSize={{ minRows: 2, maxRows: 5 }}
            value={comment}
            onChange={(event) => {
              setComment(event.target.value);
              setKey(undefined);
            }}
          />
        </Form.Item>
        <Button
          block
          type="primary"
          htmlType="submit"
          loading={create.isPending}
          disabled={!wallet || !currency || !validAmount}
        >
          {key && !create.isPending ? "Повторить отправку" : "Импортировать чек"}
        </Button>
      </Form>
    </ExpenseDialog>
  );
}
