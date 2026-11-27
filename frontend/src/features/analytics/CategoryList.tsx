import { Flex, theme, Typography } from "antd";
import { Fragment } from "react";
import { CategoryPath } from "@/features/categories/CategoryPath";
import { formatAmount, Icon } from "@/shared/ui";
import { type CategoryGroup, type CategoryRow, shareOf } from "./categoryRows";

export interface CategoryListProps {
  groups: CategoryGroup[];
  total: string;
  currencyCode: string;
}

export function CategoryList({ groups, total, currencyCode }: CategoryListProps) {
  const { token } = theme.useToken();
  const rowStyle = {
    padding: `${token.paddingSM}px 0`,
    borderBottom: `1px solid ${token.colorBorderSecondary}`,
  };

  return (
    <Flex vertical role="list" aria-label="Расходы по категориям">
      <Flex role="listitem" justify="space-between" gap={8} style={rowStyle}>
        <Typography.Text strong>По всем категориям</Typography.Text>
        <Typography.Text strong>
          {formatAmount(total)} {currencyCode}
        </Typography.Text>
      </Flex>
      {groups.map((group) => (
        <Fragment key={group.id}>
          <CategoryListRow row={group} total={total} currencyCode={currencyCode} />
          {group.descendants.map((row) => (
            <CategoryListRow
              key={row.id}
              row={row}
              total={total}
              currencyCode={currencyCode}
              path={row.path}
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
}: {
  row: CategoryRow;
  total: string;
  currencyCode: string;
  path?: string[];
}) {
  const { token } = theme.useToken();

  return (
    <Flex
      role="listitem"
      justify="space-between"
      gap={8}
      style={{
        paddingBlock: token.paddingSM,
        paddingInlineStart: path ? token.paddingLG : 0,
        borderBottom: `1px solid ${token.colorBorderSecondary}`,
      }}
    >
      <Flex align="center" gap={8} style={{ minWidth: 0 }}>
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
    </Flex>
  );
}
