import { Flex, theme, Typography } from "antd";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  dayNumber,
  formatDay,
  formatDayNumber,
  priceAxis,
  pricePointDetails,
} from "@/lib/analytics/priceStats";
import type { AnalyticsRange, PositionPricePoint } from "@/types/api/analytics";

export interface PriceChartProps {
  points: PositionPricePoint[];
  range: AnalyticsRange;
  currencyCode: string;
  unit: string;
}

export function PriceChart({ points, range, currencyCode, unit }: PriceChartProps) {
  const { token } = theme.useToken();
  const unitLabel = `${currencyCode}/${unit}`;
  const data = points.map((point) => ({
    day: dayNumber(point.date),
    value: Number(point.price),
    point,
  }));
  const { domain, ticks } = priceAxis(points, range);

  return (
    <Flex vertical gap={4}>
      <Typography.Text type="secondary">Цена, {unitLabel}</Typography.Text>
      <div role="img" aria-label={`График цены, ${unitLabel}`}>
        <ResponsiveContainer width="100%" height={280}>
          <LineChart data={data} margin={{ top: 8, right: 16, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} stroke={token.colorBorderSecondary} />
            <XAxis
              dataKey="day"
              type="number"
              domain={domain}
              ticks={ticks}
              padding={{ left: 8, right: 8 }}
              tickFormatter={formatDayNumber}
              tick={{ fill: token.colorTextSecondary }}
              stroke={token.colorBorder}
              minTickGap={8}
            />
            <YAxis
              width={64}
              domain={["auto", "auto"]}
              tick={{ fill: token.colorTextSecondary }}
              stroke={token.colorBorder}
            />
            <Tooltip
              content={({ active, payload }) => {
                const row = payload?.[0]?.payload as (typeof data)[number] | undefined;
                if (!active || !row) return null;
                return (
                  <Flex
                    vertical
                    gap={2}
                    style={{
                      background: token.colorBgElevated,
                      border: `1px solid ${token.colorBorderSecondary}`,
                      borderRadius: token.borderRadius,
                      color: token.colorText,
                      padding: 8,
                      fontSize: token.fontSizeSM,
                    }}
                  >
                    <strong>{formatDay(row.point.date)}</strong>
                    {pricePointDetails(row.point, currencyCode, unit).map(({ label, value }) => (
                      <span key={label}>
                        {label}: {value}
                      </span>
                    ))}
                  </Flex>
                );
              }}
            />
            <Line
              type="linear"
              dataKey="value"
              stroke={token.blue}
              strokeWidth={2}
              dot={{ r: 4, fill: token.blue }}
              activeDot={{ r: 6 }}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </Flex>
  );
}
