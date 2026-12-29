import { Button, Flex, Modal, Spin, Typography } from "antd";
import { useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { AiExpenseImport } from "./AiExpenseImport";
import { AiExpenseJobs } from "./AiExpenseJobs";
import { AiExpenseReview } from "./AiExpenseReview";
import { CompactPagination } from "./CompactPagination";
import { QrExpenseImport } from "./QrExpenseImport";
import { QrReceiptScanner } from "./QrReceiptScanner";
import { TransactionCard } from "./TransactionCard";
import type { TransactionKind } from "./operationKinds";
import { useCategories } from "@/features/categories/hooks/useCategories";
import { CategorySelect } from "@/features/categories/ui/CategorySelect";
import { useCurrencies } from "@/features/currencies/hooks/useCurrencies";
import { useTags } from "@/features/tags/hooks/useTags";
import { TagInput, validateTags } from "@/features/tags/ui/TagInput";
import { useAiExpenseCapability } from "@/features/transactions/hooks/useExpenseJobs";
import { useOperationBatch } from "@/features/transactions/hooks/useOperationBatch";
import { DEFAULT_PAGE_SIZE, useTransaction } from "@/features/transactions/hooks/useTransactions";
import { useWallets } from "@/features/wallets/hooks/useWallets";
import { WalletRateCard } from "@/features/wallets/ui/WalletRateCard";
import { useCurrentWorkspace } from "@/features/workspaces/hooks/useCurrentWorkspace";
import { toLocalDateTime } from "@/lib/occurredAt";
import type { OperationFiltersState } from "@/lib/transactions/operationFilters";
import type { QrReceipt } from "@/types/api/expenseJobs";
import type { Transaction } from "@/types/api/transactions";
import { EmptyState, Icon, SplitIconButton } from "@/ui";

const EXPENSE_PARAM = "expense";

interface FormState {
  open: boolean;
  transaction?: Transaction;
}

export interface OperationsTabProps {
  kind: TransactionKind;
  filters: OperationFiltersState;
  page: number;
  onPageChange: (page: number) => void;
}

/** Содержимое одной вкладки: курс, список, пагинация и форма вида операции; фильтры и страница приходят со страницы. */
export function OperationsTab({ kind, filters, page, onPageChange }: OperationsTabProps) {
  const [formState, setFormState] = useState<FormState>({ open: false });
  const workspace = useCurrentWorkspace();
  const [aiWorkspaceId, setAiWorkspaceId] = useState<string>();
  const [qrImport, setQrImport] = useState<{
    workspaceId: string;
    validated?: { qrraw: string; receipt: QrReceipt };
  }>();
  const [review, setReview] = useState<{ workspaceId: string; jobId: string }>();
  const isExpense = kind.categoryType === "expense";
  const capability = useAiExpenseCapability(isExpense).data;
  const aiEnabled = capability?.enabled === true;
  const qrEnabled = capability?.qr_enabled === true;
  const [searchParams, setSearchParams] = useSearchParams();
  const tab = searchParams.get("tab");
  const selectionScope = `${workspace?.id ?? ""}:${tab ?? ""}:${page}`;
  const [scope, setScope] = useState(selectionScope);
  const [selectionFilters, setSelectionFilters] = useState(filters);
  const [selected, setSelected] = useState<string[]>([]);
  const [selectionMode, setSelectionMode] = useState(false);
  const [action, setAction] = useState<"move" | "tags" | "delete">();
  const [categoryId, setCategoryId] = useState<string>();
  const [batchTags, setBatchTags] = useState<string[]>([]);
  const batchTagsError = validateTags(batchTags);
  const batch = useOperationBatch(kind.categoryType);
  const clearSelection = () => {
    setSelected([]);
    setSelectionMode(false);
    setAction(undefined);
    setCategoryId(undefined);
    setBatchTags([]);
  };
  if (scope !== selectionScope || selectionFilters !== filters) {
    setScope(selectionScope);
    setSelectionFilters(filters);
    clearSelection();
  }
  const toggleSelection = (id: string) => {
    if (selected.length === 1 && selected[0] === id) {
      clearSelection();
      return;
    }
    setSelectionMode(true);
    setSelected((ids) => (ids.includes(id) ? ids.filter((item) => item !== id) : [...ids, id]));
  };
  const submitBatch = () => {
    if (!selected.length || !action) return;
    const onSuccess = () => {
      clearSelection();
      onPageChange(1);
    };
    if (action === "move") {
      if (!categoryId) return;
      batch.mutate({ kind: "move", ids: selected, category_id: categoryId }, { onSuccess });
      return;
    }
    if (action === "tags") {
      if (batchTags.length === 0 || batchTagsError) return;
      batch.mutate({ kind: "tags", ids: selected, tags: batchTags }, { onSuccess });
      return;
    }
    batch.mutate({ kind: "delete", ids: selected }, { onSuccess });
  };
  const expenseId =
    kind.categoryType === "expense" && searchParams.get("tab") === "expense"
      ? (searchParams.get(EXPENSE_PARAM) ?? undefined)
      : undefined;
  const linkedExpenseQuery = useTransaction(expenseId);

  const { data: wallets = [] } = useWallets();
  const { data: categories = [] } = useCategories(kind.categoryType);
  const { data: currencies = [] } = useCurrencies();
  const { data: tagSuggestions = [] } = useTags(undefined, action === "tags");

  const dateFrom = filters.dateRange
    ? toLocalDateTime(filters.dateRange[0].startOf("day"))
    : undefined;
  const dateTo = filters.dateRange ? toLocalDateTime(filters.dateRange[1].endOf("day")) : undefined;

  const listQuery = kind.useList(
    {
      walletIds: filters.walletIds,
      categoryIds: filters.categoryIds,
      tags: filters.tags,
      untagged: filters.untagged,
      commentQuery: filters.commentQuery,
      dateFrom,
      dateTo,
    },
    { offset: (page - 1) * DEFAULT_PAGE_SIZE, limit: DEFAULT_PAGE_SIZE },
  );

  const walletNameById = useMemo(
    () => new Map(wallets.map((wallet) => [wallet.id, wallet.name])),
    [wallets],
  );
  const categoryById = useMemo(
    () => new Map(categories.map((category) => [category.id, category])),
    [categories],
  );
  const currencyCodeById = useMemo(
    () => new Map(currencies.map((currency) => [currency.id, currency.code])),
    [currencies],
  );
  const decimalPlacesById = useMemo(
    () => new Map(currencies.map((currency) => [currency.id, currency.decimalPlaces])),
    [currencies],
  );
  const selectedWalletId = filters.walletIds?.length === 1 ? filters.walletIds[0] : undefined;
  const selectedWallet = wallets.find((wallet) => wallet.id === selectedWalletId);

  const openCreate = () => setFormState({ open: true });
  const openEdit = (transaction: Transaction) => {
    if (transaction.linked_expense_id) {
      setSearchParams({ tab: "expense", [EXPENSE_PARAM]: transaction.linked_expense_id });
      return;
    }
    setFormState({ open: true, transaction });
  };
  const closeForm = () => {
    setFormState({ open: false });
    if (expenseId) {
      const next = new URLSearchParams(searchParams);
      next.delete(EXPENSE_PARAM);
      setSearchParams(next, { replace: true });
    }
  };

  const items = listQuery.data?.items ?? [];
  const total = listQuery.data?.total ?? 0;
  const hasSelectableItems = items.some((item) => !item.linked_expense_id);
  const menuItems = [];
  if (isExpense && workspace) {
    if (aiEnabled) {
      menuItems.push({ key: "ai-receipt", label: "AI чек", icon: <Icon name="sparkles" /> });
    }
    if (qrEnabled) menuItems.push({ key: "qr-receipt", label: "QR (Россия)" });
  }
  const createAction = (
    <SplitIconButton
      label="Добавить"
      onClick={openCreate}
      menuLabel="Варианты добавления"
      menuItems={menuItems}
      onMenuClick={({ key }) => {
        if (!workspace) return;
        if (key === "qr-receipt") setQrImport({ workspaceId: workspace.id });
        if (key === "ai-receipt") setAiWorkspaceId(workspace.id);
      }}
    />
  );

  return (
    <Flex vertical gap={16}>
      {selectionMode ? (
        <Flex gap={8} align="center" wrap>
          <Typography.Text role="status">Выбрано: {selected.length}</Typography.Text>
          <Button
            aria-label="Перенести"
            title="Перенести"
            icon={<Icon name="folder-input" />}
            disabled={!selected.length || batch.isPending}
            onClick={() => setAction("move")}
          />
          <Button
            aria-label="Добавить теги"
            title="Добавить теги"
            icon={<Icon name="tag" />}
            disabled={!selected.length || batch.isPending}
            onClick={() => setAction("tags")}
          />
          <Button
            aria-label="Удалить"
            title="Удалить"
            icon={<Icon name="trash-2" />}
            danger
            disabled={!selected.length || batch.isPending}
            onClick={() => setAction("delete")}
          />
          <Button
            aria-label="Отменить выбор"
            title="Отменить выбор"
            icon={<Icon name="x" />}
            disabled={batch.isPending}
            onClick={clearSelection}
          />
        </Flex>
      ) : (
        <Flex justify="space-between" align="center" gap={8}>
          {hasSelectableItems ? (
            <Button
              aria-label="Выбрать операции"
              title="Выбрать операции"
              icon={<Icon name="list-checks" />}
              onClick={() => setSelectionMode(true)}
            />
          ) : null}
          <div style={{ marginInlineStart: "auto" }}>{createAction}</div>
        </Flex>
      )}
      {selectedWallet !== undefined ? (
        <WalletRateCard wallet={selectedWallet} currencyCodeById={currencyCodeById} />
      ) : null}
      {isExpense && workspace && (
        <AiExpenseJobs
          key={`jobs-${workspace.id}`}
          wallets={wallets}
          onOpen={(jobId) => setReview({ workspaceId: workspace.id, jobId })}
        />
      )}
      {listQuery.isPending ? (
        <Spin />
      ) : items.length === 0 ? (
        <EmptyState icon="banknote" title={kind.emptyTitle} />
      ) : (
        <>
          <Flex vertical gap={8}>
            {items.map((transaction) => {
              const category = categoryById.get(transaction.category_id);
              return (
                <TransactionCard
                  key={transaction.id}
                  transaction={transaction}
                  walletName={walletNameById.get(transaction.wallet_id)}
                  category={category && { name: category.name, icon: category.icon }}
                  currencyCodeById={currencyCodeById}
                  workspaceCurrencyId={workspace?.currency_id}
                  decimalPlacesById={decimalPlacesById}
                  onEdit={openEdit}
                  selectionMode={selectionMode}
                  selected={selected.includes(transaction.id)}
                  onSelect={
                    transaction.linked_expense_id || batch.isPending
                      ? undefined
                      : () => toggleSelection(transaction.id)
                  }
                />
              );
            })}
          </Flex>
          <CompactPagination
            current={page}
            total={Math.ceil(total / DEFAULT_PAGE_SIZE)}
            onChange={onPageChange}
          />
        </>
      )}
      {action ? (
        <Modal
          open
          title={
            action === "move"
              ? "Перенести операции"
              : action === "tags"
                ? "Добавить теги"
                : "Удалить операции"
          }
          okText={action === "move" ? "Перенести" : action === "tags" ? "Добавить" : "Удалить"}
          cancelText="Отмена"
          confirmLoading={batch.isPending}
          closable={!batch.isPending}
          mask={{ closable: !batch.isPending }}
          keyboard={!batch.isPending}
          cancelButtonProps={{ disabled: batch.isPending }}
          okButtonProps={{
            danger: action === "delete",
            disabled:
              (action === "move" && !categoryId) ||
              (action === "tags" && (batchTags.length === 0 || Boolean(batchTagsError))),
          }}
          onOk={submitBatch}
          onCancel={() => {
            setAction(undefined);
            setCategoryId(undefined);
            setBatchTags([]);
          }}
        >
          {action === "move" ? (
            <CategorySelect
              aria-label="Новая категория"
              placeholder="Новая категория"
              style={{ width: "100%" }}
              categories={categories}
              value={categoryId}
              onChange={setCategoryId}
              disabled={batch.isPending}
            />
          ) : action === "tags" ? (
            <Flex vertical gap={8} style={{ minWidth: 0 }}>
              <TagInput
                aria-label="Теги"
                value={batchTags}
                onChange={setBatchTags}
                suggestions={tagSuggestions}
                disabled={batch.isPending}
              />
              {batchTagsError ? (
                <Typography.Text type="danger" role="alert">
                  {batchTagsError}
                </Typography.Text>
              ) : null}
            </Flex>
          ) : (
            <Typography.Text>Выбрано для удаления: {selected.length}</Typography.Text>
          )}
        </Modal>
      ) : null}
      {expenseId && linkedExpenseQuery.isPending ? <Spin /> : null}
      <kind.Form
        open={formState.open || Boolean(expenseId && linkedExpenseQuery.data)}
        transaction={formState.transaction ?? (expenseId ? linkedExpenseQuery.data : undefined)}
        onClose={closeForm}
      />
      {isExpense && aiEnabled && workspace && aiWorkspaceId === workspace.id ? (
        <AiExpenseImport
          key={`photo-${workspace.id}`}
          wallets={wallets}
          categories={categories}
          currencies={currencies}
          workspaceCurrencyId={workspace.currency_id}
          onClose={() => setAiWorkspaceId(undefined)}
        />
      ) : null}
      {isExpense &&
        qrEnabled &&
        qrImport &&
        qrImport.workspaceId === workspace?.id &&
        (qrImport.validated ? (
          <QrExpenseImport
            key={`qr-form-${workspace.id}`}
            {...qrImport.validated}
            wallets={wallets}
            categories={categories}
            currencies={currencies}
            onClose={() => setQrImport(undefined)}
          />
        ) : (
          <QrReceiptScanner
            key={`qr-scanner-${workspace.id}`}
            onClose={() => setQrImport(undefined)}
            onValidated={(qrraw, receipt) =>
              setQrImport({ workspaceId: workspace.id, validated: { qrraw, receipt } })
            }
          />
        ))}
      {isExpense && review && review.workspaceId === workspace?.id && (
        <AiExpenseReview
          key={review.jobId}
          jobId={review.jobId}
          categories={categories}
          currencies={currencies}
          onClose={() => setReview(undefined)}
          onSaved={() => {
            setReview(undefined);
            onPageChange(1);
          }}
        />
      )}
    </Flex>
  );
}
