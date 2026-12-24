import { Alert, Button, Card, Flex, Form, Input, Spin, Typography } from "antd";
import dayjs from "dayjs";
import { useEffect, useState } from "react";
import { ExpenseDialog } from "./ExpenseDialog";
import { CategorySelect } from "@/features/categories/ui/CategorySelect";
import {
  type EditableExpenseBlock,
  useExpenseReviewDraft,
} from "@/features/transactions/hooks/ExpenseDraftProvider";
import {
  isDefinitiveSubmissionError,
  useExpenseJobResult,
  useExpenseJobState,
  useExpenseSubmission,
  useRefineExpenseJob,
} from "@/features/transactions/hooks/useExpenseJobs";
import { useToast } from "@/hooks/useToast";
import { formatAmount } from "@/lib/moneyInput";
import { amountToUnits, isPositiveAmount, unitsToAmount } from "@/lib/transactions/expenseAmounts";
import type { Category } from "@/types/api/categories";
import type { Currency } from "@/types/api/currencies";
import type {
  ExpenseConfirmationBlock,
  ExpenseDraft,
  ExpenseJob,
  ExpensePreview,
} from "@/types/api/expenseJobs";
import { DayPicker, Icon, MoneyInput } from "@/ui";

function blockTotal(block: EditableExpenseBlock, places: number) {
  return block.items.reduce((sum, { amount }) => sum + amountToUnits(amount, places), 0n);
}

function isValidTopup(amount: string | null | undefined, places: number | undefined) {
  if (!amount || /^0+(?:\.0*)?$/.test(amount)) return true;
  return places !== undefined && isPositiveAmount(amount, places);
}

function hasRepeatedCategories(block: EditableExpenseBlock) {
  return new Set(block.items.map(({ category_id }) => category_id)).size !== block.items.length;
}

function buildBlock(
  block: EditableExpenseBlock,
  places: number,
  topupPlaces: number | undefined,
): ExpenseConfirmationBlock | undefined {
  if (
    !block.occurred_at ||
    !block.items.length ||
    hasRepeatedCategories(block) ||
    block.items.some(
      ({ amount, auto_topup_amount, comment }) =>
        !isPositiveAmount(amount, places) ||
        !isValidTopup(auto_topup_amount, topupPlaces) ||
        (comment?.length ?? 0) > 1000,
    )
  )
    return;
  const total = blockTotal(block, places);
  if (block.needs_wallet_amount && amountToUnits(block.walletAmount, places) !== total) return;
  if (!isPositiveAmount(unitsToAmount(total, places), places)) return;
  return {
    id: block.id,
    occurred_at: block.occurred_at,
    wallet_amount: unitsToAmount(total, places),
    items: block.items.map(({ category_id, amount, auto_topup_amount, comment }) => ({
      category_id,
      amount,
      comment,
      ...(topupPlaces === undefined
        ? {}
        : {
            auto_topup_amount:
              auto_topup_amount && isPositiveAmount(auto_topup_amount, topupPlaces)
                ? auto_topup_amount
                : null,
          }),
    })),
  };
}

interface ExpenseReviewProps {
  jobId: string;
  categories: Category[];
  currencies: Currency[];
  onClose: () => void;
  onSaved: () => void;
}

export function AiExpenseReview({
  jobId,
  categories,
  currencies,
  onClose,
  onSaved,
}: ExpenseReviewProps) {
  const { draft, get, update, replace } = useExpenseReviewDraft(jobId);
  const { preview, blocks, saving, submission, completed } = draft;
  const [initialCompletion] = useState(completed);
  const [refining, setRefining] = useState(false);
  const [remark, setRemark] = useState("");
  const result = useExpenseJobResult(jobId, !preview && !completed && !refining, receivePreview);
  useExpenseJobState(jobId, refining, receiveJobState);
  const refine = useRefineExpenseJob(jobId);
  const save = useExpenseSubmission(jobId);
  const toast = useToast();
  const trimmedRemark = remark.trim();
  const actionLabel = submission && !saving ? "Повторить сохранение" : "Добавить расходы";

  useEffect(() => {
    if (completed && completed !== initialCompletion) onSaved();
  }, [completed, initialCompletion, onSaved]);

  function receiveJobState({ status, refine_error_code }: ExpenseJob) {
    if (status === "queued" || status === "running") return;
    if (refine_error_code || status === "failed")
      toast.error("Не удалось доработать результат. Показан предыдущий вариант.");
    setRefining(false);
  }

  function receivePreview(value: ExpensePreview) {
    const current = get();
    if (current?.preview) return;
    replace(current, {
      preview: value,
      blocks: value.blocks.map((block) => ({
        ...block,
        walletAmount: "",
        items: block.items.map((item, index) => ({
          ...item,
          key: `${item.category_id}:${index}`,
          amount: block.needs_wallet_amount ? "" : formatAmount(item.amount, 0),
          auto_topup_amount: item.auto_topup_amount
            ? formatAmount(item.auto_topup_amount, 0)
            : null,
        })),
      })),
    });
  }

  const currency = currencies.find(({ code }) => code === preview?.currency);
  const places = currency?.decimalPlaces ?? 0;
  const total = blocks.reduce((sum, block) => sum + blockTotal(block, places), 0n);
  const expected = preview?.wallet_amount
    ? amountToUnits(preview.wallet_amount, places)
    : undefined;
  const difference = expected === undefined ? 0n : total - expected;
  const topupCurrency = preview?.auto_topup_amount
    ? currencies.find(({ code }) => code === preview.auto_topup_currency)
    : undefined;
  const topupPlaces = topupCurrency?.decimalPlaces;
  const topupTotal =
    topupPlaces === undefined
      ? 0n
      : blocks.reduce(
          (sum, block) =>
            sum +
            block.items.reduce(
              (blockSum, row) => blockSum + amountToUnits(row.auto_topup_amount ?? "", topupPlaces),
              0n,
            ),
          0n,
        );
  const topupDifference =
    topupPlaces === undefined
      ? 0n
      : topupTotal - amountToUnits(preview?.auto_topup_amount ?? "", topupPlaces);
  const confirmation = blocks.map((block) => buildBlock(block, places, topupPlaces));
  const valid = Boolean(
    currency &&
    (!preview?.auto_topup_amount || topupCurrency) &&
    blocks.length &&
    difference === 0n &&
    topupDifference === 0n &&
    confirmation.every(Boolean),
  );

  async function sendRemark() {
    if (!trimmedRemark || refining || refine.isPending || submission) return;
    try {
      await refine.mutateAsync(trimmedRemark);
    } catch {
      return;
    }
    update({ ...draft, preview: undefined, blocks: [] });
    setRemark("");
    setRefining(true);
  }

  async function submit() {
    if (saving || (!submission && !valid)) return;
    const snapshot = submission ?? {
      key: crypto.randomUUID(),
      blocks: confirmation.filter((block) => block !== undefined),
    };
    const pending = { ...draft, saving: true, submission: snapshot };
    if (!update(pending)) return;
    try {
      await save.mutateAsync(snapshot);
      if (replace(pending, { blocks: [], completed: snapshot.key }))
        toast.success("Расходы добавлены");
    } catch (error) {
      replace(pending, {
        ...pending,
        saving: false,
        submission: isDefinitiveSubmissionError(error) ? undefined : snapshot,
      });
    }
  }

  return (
    <ExpenseDialog title="Проверьте расходы" onClose={onClose}>
      {result.isError && !preview ? (
        <Alert
          type="error"
          title="Не удалось получить результат распознавания"
          action={
            <Button loading={result.isFetching} onClick={() => void result.refetch()}>
              Повторить
            </Button>
          }
        />
      ) : !preview ? (
        <Flex vertical align="center" gap={8}>
          <Spin />
          {refining && <Typography.Text>Дорабатываем результат…</Typography.Text>}
        </Flex>
      ) : !currency ? (
        <Alert type="error" title="Валюта кошелька недоступна" />
      ) : (
        <Flex vertical gap={16}>
          {preview.warnings.map((warning, index) => (
            <Alert type="warning" title={warning} key={index} />
          ))}
          {blocks.map((block, index) => (
            <ReviewBlock
              key={block.id}
              block={block}
              index={index}
              currency={currency}
              topupCurrency={topupCurrency}
              categories={categories}
              disabled={Boolean(submission)}
              onChange={(next) =>
                update({
                  ...draft,
                  blocks: blocks.map((item) => (item.id === block.id ? next : item)),
                })
              }
            />
          ))}
          <Typography.Text strong aria-live="polite">
            Итого: {unitsToAmount(total, places)} {currency.code}
          </Typography.Text>
          {difference !== 0n && (
            <Alert
              type="warning"
              title={`Разница со списанием: ${unitsToAmount(difference, places)} ${currency.code}`}
            />
          )}
          {topupCurrency && (
            <Typography.Text aria-live="polite">
              Итого эквивалент: {unitsToAmount(topupTotal, topupCurrency.decimalPlaces)}{" "}
              {topupCurrency.code}
            </Typography.Text>
          )}
          {preview.auto_topup_amount && !topupCurrency && (
            <Alert type="error" title="Валюта эквивалента недоступна" />
          )}
          {topupCurrency && topupDifference !== 0n && (
            <Alert
              type="warning"
              title={`Разница по эквиваленту: ${unitsToAmount(topupDifference, topupCurrency.decimalPlaces)} ${topupCurrency.code}`}
            />
          )}
          {!submission && (
            <Flex vertical gap={8}>
              <Typography.Text strong>Что исправить?</Typography.Text>
              <Input.TextArea
                aria-label="Что исправить"
                placeholder="Например: молоко отнеси в еду"
                maxLength={1000}
                autoSize={{ minRows: 2, maxRows: 5 }}
                value={remark}
                disabled={saving || refine.isPending}
                onChange={(event) => setRemark(event.target.value)}
              />
              <Typography.Text type="secondary">
                Ручные правки ниже будут заменены доработанным результатом.
              </Typography.Text>
              <Button
                block
                aria-label="Доработать"
                loading={refine.isPending}
                disabled={!trimmedRemark || saving}
                onClick={() => void sendRemark()}
              >
                Доработать
              </Button>
            </Flex>
          )}
          {submission && !saving && (
            <Alert
              type="warning"
              title="Не удалось подтвердить сохранение. Повторите отправку этой пачки."
            />
          )}
          <Button
            type="primary"
            block
            loading={saving}
            aria-label={actionLabel}
            disabled={!submission && !valid}
            onClick={() => void submit()}
          >
            {actionLabel}
          </Button>
        </Flex>
      )}
    </ExpenseDialog>
  );
}

interface ReviewBlockProps {
  block: EditableExpenseBlock;
  index: number;
  currency: Currency;
  topupCurrency?: Currency;
  categories: Category[];
  disabled: boolean;
  onChange: (next: EditableExpenseBlock) => void;
}

function ReviewBlock({
  block,
  index,
  currency,
  topupCurrency,
  categories,
  disabled,
  onChange,
}: ReviewBlockProps) {
  const places = currency.decimalPlaces;
  const topupPlaces = topupCurrency?.decimalPlaces;
  const total = blockTotal(block, places);
  const needsAmount = block.needs_wallet_amount && !isPositiveAmount(block.walletAmount, places);
  const difference =
    !block.needs_wallet_amount || needsAmount
      ? 0n
      : total - amountToUnits(block.walletAmount, places);
  const prefix = `review-block-${index}`;

  function editRow(key: string, patch: Partial<ExpenseDraft>) {
    onChange({
      ...block,
      items: block.items.map((row) => (row.key === key ? { ...row, ...patch } : row)),
    });
  }

  function chooseCategory(key: string, categoryId: string) {
    const row = block.items.find((item) => item.key === key);
    const target = block.items.find((item) => item.key !== key && item.category_id === categoryId);
    if (row && target) {
      const amount =
        isPositiveAmount(row.amount, places) && isPositiveAmount(target.amount, places)
          ? unitsToAmount(
              amountToUnits(row.amount, places) + amountToUnits(target.amount, places),
              places,
            )
          : "";
      const combinedTopup =
        topupPlaces === undefined
          ? 0n
          : amountToUnits(row.auto_topup_amount ?? "", topupPlaces) +
            amountToUnits(target.auto_topup_amount ?? "", topupPlaces);
      const auto_topup_amount =
        topupPlaces !== undefined && combinedTopup > 0n
          ? unitsToAmount(combinedTopup, topupPlaces)
          : null;
      const comment = [target.comment, row.comment].filter(Boolean).join(", ");
      onChange({
        ...block,
        items: block.items
          .filter((item) => item.key !== key)
          .map((item) =>
            item.key === target.key
              ? { ...item, amount, auto_topup_amount, comment: comment || null }
              : item,
          ),
      });
    } else {
      editRow(key, { category_id: categoryId });
    }
  }

  return (
    <Card size="small" title={`Чеки на ${formatAmount(block.receipt_total, 0)} ${block.currency}`}>
      <Flex vertical gap={12}>
        <label htmlFor={`${prefix}-date`}>Дата расходов</label>
        <Form disabled={disabled} component={false}>
          <DayPicker
            id={`${prefix}-date`}
            value={block.occurred_at ? dayjs(block.occurred_at) : null}
            onChange={(date) =>
              onChange({ ...block, occurred_at: date?.format("YYYY-MM-DD") ?? null })
            }
          />
        </Form>
        {!block.occurred_at && (
          <Typography.Text type="danger">Укажите дату расходов.</Typography.Text>
        )}
        {block.needs_wallet_amount && (
          <>
            <label htmlFor={`${prefix}-wallet`}>Сумма списания по блоку ({currency.code})</label>
            <MoneyInput
              id={`${prefix}-wallet`}
              value={block.walletAmount}
              decimalPlaces={places}
              disabled={disabled}
              onChange={(walletAmount) => onChange({ ...block, walletAmount })}
            />
            {needsAmount && (
              <Typography.Text type="danger">
                Укажите списание и суммы расходов в валюте кошелька.
              </Typography.Text>
            )}
            {difference !== 0n && (
              <Typography.Text type="danger">
                Разница по блоку: {unitsToAmount(difference, places)} {currency.code}
              </Typography.Text>
            )}
          </>
        )}
        {hasRepeatedCategories(block) && (
          <Typography.Text type="danger">
            Оставьте одну строку на категорию в блоке.
          </Typography.Text>
        )}
        {block.items.map((item, rowIndex) => (
          <Flex key={item.key} vertical gap={4}>
            <div
              style={{
                display: "grid",
                gridTemplateColumns: "minmax(0, 1.35fr) minmax(0, 1fr) auto",
                alignItems: "start",
                gap: 4,
              }}
            >
              <CategorySelect
                categories={categories}
                aria-label={`Категория расхода ${rowIndex + 1}`}
                value={item.category_id}
                disabled={disabled}
                onChange={(categoryId) => chooseCategory(item.key, categoryId)}
                style={{ minWidth: 0 }}
              />
              <Flex vertical gap={4} style={{ minWidth: 0 }}>
                <MoneyInput
                  aria-label={`Сумма (${currency.code})`}
                  suffix={currency.code}
                  value={item.amount}
                  decimalPlaces={places}
                  disabled={disabled}
                  onChange={(amount) => editRow(item.key, { amount })}
                />
                {topupCurrency && (
                  <MoneyInput
                    aria-label={`Эквивалент (${topupCurrency.code})`}
                    suffix={topupCurrency.code}
                    value={item.auto_topup_amount ?? ""}
                    decimalPlaces={topupCurrency.decimalPlaces}
                    disabled={disabled}
                    onChange={(value) => editRow(item.key, { auto_topup_amount: value || null })}
                  />
                )}
              </Flex>
              <Button
                aria-label="Удалить расход"
                title="Удалить расход"
                icon={<Icon name="trash-2" />}
                disabled={disabled || block.items.length < 2}
                onClick={() =>
                  onChange({ ...block, items: block.items.filter(({ key }) => key !== item.key) })
                }
              />
            </div>
            <Input.TextArea
              aria-label="Комментарий операции"
              placeholder="Комментарий"
              value={item.comment ?? ""}
              maxLength={1000}
              autoSize={{ minRows: 1, maxRows: 3 }}
              disabled={disabled}
              onChange={(event) => editRow(item.key, { comment: event.target.value || null })}
            />
            {!isPositiveAmount(item.amount, places) && (
              <Typography.Text type="danger">Укажите положительную сумму.</Typography.Text>
            )}
            {!isValidTopup(item.auto_topup_amount, topupPlaces) && (
              <Typography.Text type="danger">Проверьте сумму эквивалента.</Typography.Text>
            )}
            {(item.comment?.length ?? 0) > 1000 && (
              <Typography.Text type="danger">
                Сократите комментарий до 1000 символов.
              </Typography.Text>
            )}
          </Flex>
        ))}
        <Typography.Text>
          Итого по блоку: {unitsToAmount(total, places)} {currency.code}
        </Typography.Text>
      </Flex>
    </Card>
  );
}
