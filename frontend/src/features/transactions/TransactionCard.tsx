import { Card, Flex, Typography } from "antd";
import dayjs from "dayjs";
import type { KeyboardEvent } from "react";
import { formatAmount, Icon } from "@/shared/ui";
import { useOperationHold } from "./useOperationHold";
import type { Transaction } from "./Transaction";

export interface TransactionCardProps {
  transaction: Transaction;
  walletName: string | undefined;
  category: { name: string; icon: string } | undefined;
  currencyCodeById: Map<string, string>;
  workspaceCurrencyId?: string;
  decimalPlacesById?: Map<string, number>;
  selected?: boolean;
  selectionMode?: boolean;
  onSelect?: () => void;
  onEdit: (transaction: Transaction) => void;
}

/** Компактная карточка пополнения или расхода; нажатие на неё открывает форму редактирования. */
export function TransactionCard({
  transaction,
  walletName,
  category,
  currencyCodeById,
  workspaceCurrencyId,
  decimalPlacesById,
  onEdit,
  selected,
  selectionMode,
  onSelect,
}: TransactionCardProps) {
  const { consumeClick, ...pointerHandlers } = useOperationHold(
    selectionMode ? undefined : onSelect,
  );
  const activate = () => {
    if (selectionMode) onSelect?.();
    else onEdit(transaction);
  };
  const workspaceCode = workspaceCurrencyId ? currencyCodeById.get(workspaceCurrencyId) : undefined;
  const formatForCurrency = (amount: string, currencyId: string) =>
    formatAmount(amount, Math.min(decimalPlacesById?.get(currencyId) ?? 2, 2));
  const hasWorkspaceLeg = transaction.legs.some((leg) => leg.currency_id === workspaceCurrencyId);
  const handleKeyDown = (event: KeyboardEvent) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      activate();
    }
  };

  return (
    <Card
      size="small"
      hoverable
      aria-label={transaction.linked_expense_id ? "Открыть связанный расход" : undefined}
      role="button"
      tabIndex={0}
      aria-pressed={selectionMode && onSelect ? Boolean(selected) : undefined}
      aria-disabled={selectionMode && !onSelect ? true : undefined}
      style={onSelect ? { userSelect: "none" } : undefined}
      {...pointerHandlers}
      onContextMenu={(event) => {
        if (onSelect) event.preventDefault();
      }}
      onClick={() => {
        if (!consumeClick()) activate();
      }}
      onKeyDown={handleKeyDown}
    >
      <Flex vertical gap={4}>
        <Flex align="center" justify="space-between" gap={8}>
          <Flex align="center" gap={8} style={{ minWidth: 0 }}>
            {selectionMode && onSelect ? <span aria-hidden>{selected ? "☑" : "☐"}</span> : null}
            {category ? <Icon name={category.icon} /> : null}
            <Typography.Text strong ellipsis>
              {category?.name ?? "…"}
            </Typography.Text>
          </Flex>
          <Flex vertical align="flex-end">
            {transaction.legs.map((leg) => (
              <Typography.Text key={leg.currency_id} strong>
                {formatForCurrency(leg.amount, leg.currency_id)}{" "}
                {currencyCodeById.get(leg.currency_id) ?? "…"}
              </Typography.Text>
            ))}
            {workspaceCurrencyId &&
            workspaceCode &&
            !hasWorkspaceLeg &&
            transaction.workspace_amount !== undefined ? (
              <Typography.Text type="secondary">
                {transaction.workspace_amount === null
                  ? `Нет курса к ${workspaceCode}`
                  : `${formatForCurrency(transaction.workspace_amount, workspaceCurrencyId)} ${workspaceCode}`}
              </Typography.Text>
            ) : null}
          </Flex>
        </Flex>
        {transaction.linked_expense_id ? (
          <Flex align="center" justify="space-between" gap={8} wrap>
            <Typography.Text type="secondary">Автопополнение</Typography.Text>
            <Typography.Text underline>Открыть расход</Typography.Text>
          </Flex>
        ) : null}
        <Typography.Text type="secondary" ellipsis>
          {walletName ?? "…"} · {dayjs(transaction.occurred_at).format("DD.MM.YYYY HH:mm")}
        </Typography.Text>
        {transaction.comment ? (
          <Typography.Text type="secondary" ellipsis>
            {transaction.comment}
          </Typography.Text>
        ) : null}
      </Flex>
    </Card>
  );
}
