import { CompactPagination } from "./CompactPagination";
import { Button, Dropdown, Flex, Modal, Space, Spin, Typography } from "antd";
import { useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useCurrentWorkspace } from "@/features/workspaces/useCurrentWorkspace";
import { CategorySelect } from "@/features/categories/CategorySelect";
import { useCategories } from "@/features/categories/useCategories";
import { useWallets } from "@/features/wallets/useWallets";
import { WalletRateCard } from "@/features/wallets/WalletRateCard";
import { EmptyState, Icon, toLocalDateTime, useCurrencies } from "@/shared/ui";
import type { Transaction } from "./Transaction";
import type { OperationFiltersState } from "./operationFilters";
import type { TransactionKind } from "./operationKinds";
import { TransactionCard } from "./TransactionCard";
import { DEFAULT_PAGE_SIZE, useTransaction } from "./useTransactions";

import { useOperationBatch } from "./useOperationBatch";
import { AiExpenseImport } from "./ai/AiExpenseImport";
import { AiExpenseJobs } from "./ai/AiExpenseJobs";
import { AiExpenseReview } from "./ai/AiExpenseReview";
import { useAiExpenseCapability } from "./ai/aiExpenseApi";

const EXPENSE_PARAM = "expense";

interface FormState {
  open: boolean;
  transaction?: Transaction;
}

export interface OperationsTabProps {
  kind: TransactionKind;
  filters: OperationFiltersState;
}

/** Содержимое одной вкладки: курс, список, пагинация и форма вида операции; фильтры приходят со страницы. */
export function OperationsTab({ kind, filters }: OperationsTabProps) {
  const [page, setPage] = useState(1); // 1-based, antd Pagination
  const [pageFilters, setPageFilters] = useState(filters);
  if (pageFilters !== filters) {
    setPageFilters(filters);
    setPage(1); // любая смена фильтров сбрасывает пагинацию на первую страницу
  }
  const [formState, setFormState] = useState<FormState>({ open: false });
  const workspace = useCurrentWorkspace();
  const [aiWorkspaceId, setAiWorkspaceId] = useState<string>();
  const [review, setReview] = useState<{ workspaceId: string; jobId: string }>();
  const isExpense = kind.categoryType === "expense";
  const aiEnabled = useAiExpenseCapability(isExpense).data?.enabled === true;
  const [searchParams, setSearchParams] = useSearchParams();
  const tab = searchParams.get("tab");
  const selectionScope = `${workspace?.id ?? ""}:${tab ?? ""}:${page}`;
  const [scope, setScope] = useState(selectionScope);
  const [selected, setSelected] = useState<string[]>([]);
  const [selectionMode, setSelectionMode] = useState(false);
  const [action, setAction] = useState<"move" | "delete">();
  const [categoryId, setCategoryId] = useState<string>();
  const batch = useOperationBatch(kind.categoryType);
  const clearSelection = () => {
    setSelected([]);
    setSelectionMode(false);
    setAction(undefined);
    setCategoryId(undefined);
  };
  if (scope !== selectionScope || pageFilters !== filters) {
    setScope(selectionScope);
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
    if (!selected.length || (action === "move" && !categoryId)) return;
    batch.mutate(
      { ids: selected, category_id: action === "move" ? categoryId : undefined },
      {
        onSuccess: () => {
          clearSelection();
          setPage(1);
        },
      },
    );
  };
  const expenseId =
    kind.categoryType === "expense" && searchParams.get("tab") === "expense"
      ? (searchParams.get(EXPENSE_PARAM) ?? undefined)
      : undefined;
  const linkedExpenseQuery = useTransaction(expenseId);

  const { data: wallets = [] } = useWallets();
  const { data: categories = [] } = useCategories(kind.categoryType);
  const { data: currencies = [] } = useCurrencies();

  const dateFrom = filters.dateRange
    ? toLocalDateTime(filters.dateRange[0].startOf("day"))
    : undefined;
  const dateTo = filters.dateRange ? toLocalDateTime(filters.dateRange[1].endOf("day")) : undefined;

  const listQuery = kind.useList(
    {
      walletIds: filters.walletIds,
      categoryIds: filters.categoryIds,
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
  const createButton = (
    <Button
      aria-label="Добавить"
      title="Добавить"
      icon={<Icon name="plus" />}
      type="primary"
      onClick={openCreate}
    />
  );
  const createAction =
    isExpense && aiEnabled && workspace ? (
      <Space.Compact>
        {createButton}
        <Dropdown
          trigger={["click"]}
          menu={{
            items: [{ key: "ai-receipt", label: "AI чек", icon: <Icon name="sparkles" /> }],
            onClick: () => setAiWorkspaceId(workspace.id),
          }}
        >
          <Button
            type="primary"
            aria-label="Варианты добавления"
            aria-haspopup="menu"
            title="Варианты добавления"
            icon={<Icon name="ellipsis" />}
          />
        </Dropdown>
      </Space.Compact>
    ) : (
      createButton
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
        <Flex gap={8} wrap>
          {createAction}
          {items.some((item) => !item.linked_expense_id) ? (
            <Button
              aria-label="Выбрать операции"
              title="Выбрать операции"
              icon={<Icon name="list-checks" />}
              onClick={() => setSelectionMode(true)}
            />
          ) : null}
        </Flex>
      )}
      {selectedWallet !== undefined ? (
        <WalletRateCard wallet={selectedWallet} currencyCodeById={currencyCodeById} />
      ) : null}
      {isExpense && workspace && (
        <AiExpenseJobs
          key={workspace.id}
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
            onChange={setPage}
          />
        </>
      )}
      {action ? (
        <Modal
          open
          title={action === "move" ? "Перенести операции" : "Удалить операции"}
          okText={action === "move" ? "Перенести" : "Удалить"}
          cancelText="Отмена"
          confirmLoading={batch.isPending}
          closable={!batch.isPending}
          mask={{ closable: !batch.isPending }}
          keyboard={!batch.isPending}
          cancelButtonProps={{ disabled: batch.isPending }}
          okButtonProps={{
            danger: action === "delete",
            disabled: action === "move" && !categoryId,
          }}
          onOk={submitBatch}
          onCancel={() => {
            setAction(undefined);
            setCategoryId(undefined);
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
          key={workspace.id}
          wallets={wallets}
          categories={categories}
          currencies={currencies}
          workspaceCurrencyId={workspace.currency_id}
          onClose={() => setAiWorkspaceId(undefined)}
        />
      ) : null}
      {isExpense && review && review.workspaceId === workspace?.id && (
        <AiExpenseReview
          key={review.jobId}
          jobId={review.jobId}
          categories={categories}
          currencies={currencies}
          onClose={() => setReview(undefined)}
          onSaved={() => {
            setReview(undefined);
            setPage(1);
          }}
        />
      )}
    </Flex>
  );
}
