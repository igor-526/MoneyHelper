import { Flex, theme, Typography } from "antd";
import { Fragment } from "react";
import styles from "./CategoryDrilldown.module.css";
import { CategoryPath } from "@/features/categories/ui/CategoryPath";
import type { CategoryDrilldownTarget } from "@/lib/analytics/analyticsNavigation";
import { type CategoryGroup, type CategoryRow, shareOf } from "@/lib/analytics/categoryRows";
import { formatAmount } from "@/lib/moneyInput";
import type { AnalyticsDirection } from "@/types/api/analytics";
import { Icon } from "@/ui";

const LIST_LABELS: Record<AnalyticsDirection, string> = {
  expense: "Расходы по категориям",
  income: "Пополнения по категориям",
};

export interface CategoryListProps {
  direction: AnalyticsDirection;
  groups: CategoryGroup[];
  total: string;
  currencyCode: string;
  onSelectCategory: (target: CategoryDrilldownTarget) => void;
}

export function CategoryList({
  direction,
  groups,
  total,
  currencyCode,
  onSelectCategory,
}: CategoryListProps) {
  const { token } = theme.useToken();
  const rowStyle = {
    padding: `${token.paddingSM}px 0`,
    borderBottom: `1px solid ${token.colorBorderSecondary}`,
  };

  return (
    <Flex vertical role="list" aria-label={LIST_LABELS[direction]}>
      <Flex role="listitem" justify="space-between" gap={8} style={rowStyle}>
        <Typography.Text strong>По всем категориям</Typography.Text>
        <Typography.Text strong>
          {formatAmount(total)} {currencyCode}
        </Typography.Text>
      </Flex>
      {groups.map((group) => (
        <Fragment key={group.id}>
          <CategoryListRow
            row={group}
            total={total}
            currencyCode={currencyCode}
            onClick={() => onSelectCategory({ kind: "root", id: group.id })}
          />
          {group.descendants.map((row) => (
            <CategoryListRow
              key={row.id}
              row={row}
              total={total}
              currencyCode={currencyCode}
              path={row.path}
              onClick={() => onSelectCategory({ kind: "descendant", id: row.id })}
            />
          ))}
        </Fragment>
      ))}
    </Flex>
  );
}

function CategoryListRow({
  row,
  total,
  currencyCode,
  path,
  onClick,
}: {
  row: CategoryRow;
  total: string;
  currencyCode: string;
  path?: string[];
  onClick: () => void;
}) {
  const { token } = theme.useToken();

  return (
    <div
      role="listitem"
      style={{
        borderBottom: `1px solid ${token.colorBorderSecondary}`,
      }}
    >
      <button
        type="button"
        className={styles.rowButton}
        style={{
          paddingBlock: token.paddingSM,
          paddingInlineStart: path ? token.paddingLG : 0,
        }}
        onClick={onClick}
      >
        <Flex align="center" gap={8} style={{ minWidth: 0, flex: 1 }}>
          {row.icon ? (
            <span style={{ display: "flex", flexShrink: 0 }}>
              <Icon name={row.icon} />
            </span>
          ) : null}
          <CategoryPath path={path ?? [row.name]} />
        </Flex>
        <Flex vertical align="flex-end" style={{ flexShrink: 0 }}>
          <Typography.Text>
            {formatAmount(row.amount)} {currencyCode}
          </Typography.Text>
          <Typography.Text type="secondary">{shareOf(row, total).toFixed(1)}%</Typography.Text>
        </Flex>
      </button>
    </div>
  );
}
