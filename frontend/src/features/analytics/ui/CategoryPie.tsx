import { Flex, theme, Typography } from "antd";
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";
import styles from "./CategoryDrilldown.module.css";
import type { CategoryDrilldownTarget } from "@/lib/analytics/analyticsNavigation";
import { type CategoryRow, foldRows, OTHER_ROW_ID, shareOf } from "@/lib/analytics/categoryRows";
import { formatAmount } from "@/lib/moneyInput";
import type { AnalyticsDirection } from "@/types/api/analytics";

/** Не больше семи именованных секторов: остальное — «Прочие» (больше цветов на круге не различить). */
const MAX_SLICES = 7;

const CHART_LABELS: Record<AnalyticsDirection, string> = {
  expense: "Круговая диаграмма расходов по категориям",
  income: "Круговая диаграмма пополнений по категориям",
};

export interface CategoryPieProps {
  direction: AnalyticsDirection;
  rows: CategoryRow[];
  total: string;
  currencyCode: string;
  onSelectSlice: (target: CategoryDrilldownTarget) => void;
}

export function CategoryPie({
  direction,
  rows,
  total,
  currencyCode,
  onSelectSlice,
}: CategoryPieProps) {
  const { token } = theme.useToken();
  const palette = [
    token.blue,
    token.orange,
    token.green,
    token.purple,
    token.cyan,
    token.magenta,
    token.gold,
  ];
  const slices = foldRows(rows, MAX_SLICES).map((row, index) => ({
    ...row,
    value: Number(row.amount),
    color: row.id === OTHER_ROW_ID ? token.colorTextQuaternary : palette[index % palette.length],
  }));

  return (
    <Flex vertical gap={16}>
      <div role="img" aria-label={CHART_LABELS[direction]}>
        <ResponsiveContainer width="100%" height={260}>
          <PieChart>
            <Pie
              data={slices}
              dataKey="value"
              nameKey="name"
              innerRadius="55%"
              outerRadius="90%"
              paddingAngle={2}
              stroke={token.colorBgContainer}
              strokeWidth={2}
            >
              {slices.map((slice) => (
                <Cell key={slice.id} fill={slice.color} />
              ))}
            </Pie>
            <Tooltip
              formatter={(value, name) => [`${formatAmount(String(value))} ${currencyCode}`, name]}
              contentStyle={{
                background: token.colorBgElevated,
                border: `1px solid ${token.colorBorderSecondary}`,
                borderRadius: token.borderRadius,
                color: token.colorText,
              }}
              itemStyle={{ color: token.colorText }}
            />
          </PieChart>
        </ResponsiveContainer>
      </div>
      <Flex vertical gap={4} role="list" aria-label="Легенда диаграммы">
        {slices.map((slice) => (
          <div key={slice.id} role="listitem">
            <button
              type="button"
              className={styles.rowButton}
              style={{ paddingBlock: token.paddingXS }}
              onClick={() =>
                onSelectSlice(
                  slice.id === OTHER_ROW_ID
                    ? { kind: "other", rootIds: slice.foldedRootIds ?? [] }
                    : { kind: "root", id: slice.id },
                )
              }
            >
              <Flex align="center" gap={8} style={{ minWidth: 0, flex: 1 }}>
                <span
                  aria-hidden
                  style={{
                    width: 12,
                    height: 12,
                    borderRadius: 2,
                    flex: "none",
                    background: slice.color,
                  }}
                />
                <Typography.Text ellipsis>{slice.name}</Typography.Text>
              </Flex>
              <Typography.Text style={{ flexShrink: 0 }}>
                {formatAmount(slice.amount)} {currencyCode} · {shareOf(slice, total).toFixed(1)}%
              </Typography.Text>
            </button>
          </div>
        ))}
      </Flex>
    </Flex>
  );
}
