import { Button, Card, Flex, Tag, Typography, theme } from "antd";
import dayjs from "dayjs";
import { type KeyboardEvent, useState } from "react";
import { FileAttachmentsViewer } from "@/features/files/ui/FileAttachmentsViewer";
import { useOperationHold } from "@/features/transactions/hooks/useOperationHold";
import { formatAmount } from "@/lib/moneyInput";
import type { Transaction } from "@/types/api/transactions";
import { Icon } from "@/ui";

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
  const { token } = theme.useToken();
  const [viewerOpen, setViewerOpen] = useState(false);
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
  const files = transaction.files ?? [];
  const tags = transaction.tags ?? [];
  const handleKeyDown = (event: KeyboardEvent) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      activate();
    }
  };

  return (
    <>
      <Card
        size="small"
        hoverable
        aria-label={transaction.linked_expense_id ? "Открыть связанный расход" : undefined}
        role="button"
        tabIndex={0}
        aria-pressed={selectionMode && onSelect ? Boolean(selected) : undefined}
        aria-disabled={selectionMode && !onSelect ? true : undefined}
        style={onSelect ? { userSelect: "none", minWidth: 0 } : { minWidth: 0 }}
        {...pointerHandlers}
        onContextMenu={(event) => {
          if (onSelect) event.preventDefault();
        }}
        onClick={() => {
          if (!consumeClick()) activate();
        }}
        onKeyDown={handleKeyDown}
      >
        <Flex vertical gap={4} style={{ minWidth: 0 }}>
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
          <Flex align="center" justify="space-between" gap={8}>
            <Typography.Text type="secondary" ellipsis>
              {walletName ?? "…"} · {dayjs(transaction.occurred_at).format("DD.MM.YYYY HH:mm")}
            </Typography.Text>
            {files.length > 0 ? (
              selectionMode ? (
                <Flex
                  align="center"
                  gap={4}
                  aria-label={`Вложений: ${files.length}`}
                  style={{ color: token.colorTextSecondary, flexShrink: 0 }}
                >
                  <Icon name="paperclip" size={16} />
                  <span>{files.length}</span>
                </Flex>
              ) : (
                <Button
                  type="text"
                  icon={<Icon name="paperclip" size={16} />}
                  aria-label={`Вложений: ${files.length}`}
                  style={{
                    minHeight: 44,
                    minWidth: 44,
                    padding: "0 8px",
                    color: token.colorTextSecondary,
                    flexShrink: 0,
                  }}
                  onPointerDown={(event) => event.stopPropagation()}
                  onKeyDown={(event) => {
                    if (event.key === "Enter" || event.key === " ") event.stopPropagation();
                  }}
                  onClick={(event) => {
                    event.stopPropagation();
                    setViewerOpen(true);
                  }}
                >
                  {files.length}
                </Button>
              )
            ) : null}
          </Flex>
          {transaction.comment ? (
            <Typography.Text type="secondary" ellipsis>
              {transaction.comment}
            </Typography.Text>
          ) : null}
          {tags.length > 0 ? (
            <Flex wrap gap={4} aria-label="Теги" style={{ minWidth: 0 }}>
              {tags.map((tag) => (
                <Tag
                  key={tag}
                  style={{
                    marginInlineEnd: 0,
                    maxWidth: "100%",
                    whiteSpace: "normal",
                    overflowWrap: "anywhere",
                    backgroundColor: token.colorFillSecondary,
                    borderColor: token.colorBorderSecondary,
                    color: token.colorTextSecondary,
                  }}
                >
                  {tag}
                </Tag>
              ))}
            </Flex>
          ) : null}
        </Flex>
      </Card>
      {files.length > 0 ? (
        <FileAttachmentsViewer
          open={viewerOpen}
          onClose={() => setViewerOpen(false)}
          files={files}
        />
      ) : null}
    </>
  );
}
