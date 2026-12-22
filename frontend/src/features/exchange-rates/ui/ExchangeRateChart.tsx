import dayjs from "dayjs";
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
import type { ExchangeRatePoint } from "@/types/api/exchange-rates";

interface WalletRateSeries {
  id: string;
  name: string;
  points: ExchangeRatePoint[];
}

interface RateChartRow {
  date: string;
  rates: Record<string, string>;
}

function chartRows(series: WalletRateSeries[]): RateChartRow[] {
  const rows = new Map<string, RateChartRow>();
  for (const wallet of series) {
    for (const { date, rate } of wallet.points) {
      const row = rows.get(date) ?? { date, rates: {} };
      row.rates[wallet.id] = rate;
      rows.set(date, row);
    }
  }
  return [...rows.values()].sort((first, second) => first.date.localeCompare(second.date));
}

export interface ExchangeRateChartProps {
  series: WalletRateSeries[];
  currencyCode: string;
  quoteCode: string;
}

export function ExchangeRateChart({ series, currencyCode, quoteCode }: ExchangeRateChartProps) {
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
  const lines = series.map((wallet, index) => ({
    ...wallet,
    color: palette[index % palette.length],
    dash: Math.floor(index / palette.length) * 2,
  }));

  return (
    <Flex vertical gap={8}>
      <div role="img" aria-label={`График курса ${currencyCode} к ${quoteCode}`}>
        <ResponsiveContainer width="100%" height={280}>
          <LineChart data={chartRows(series)} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} stroke={token.colorBorderSecondary} />
            <XAxis
              dataKey="date"
              tickFormatter={(value: string) => dayjs(value).format("DD.MM")}
              tick={{ fill: token.colorTextSecondary }}
              stroke={token.colorBorder}
              minTickGap={16}
            />
            <YAxis
              width={64}
              tick={{ fill: token.colorTextSecondary }}
              stroke={token.colorBorder}
              domain={["auto", "auto"]}
            />
            <Tooltip
              labelFormatter={(value) => dayjs(String(value)).format("DD.MM.YYYY")}
              formatter={(value, name) => [`${value} ${quoteCode} за 1 ${currencyCode}`, name]}
              contentStyle={{
                background: token.colorBgElevated,
                border: `1px solid ${token.colorBorderSecondary}`,
                borderRadius: token.borderRadius,
                color: token.colorText,
              }}
              labelStyle={{ color: token.colorText }}
            />
            {lines.map(({ id, name, color, dash }) => (
              <Line
                key={id}
                id={`wallet-rate-${id}`}
                name={name}
                type="monotone"
                dataKey={(row: RateChartRow) => {
                  const rate = row.rates[id];
                  return rate === undefined ? null : Number(rate);
                }}
                stroke={color}
                strokeWidth={2}
                strokeDasharray={dash ? `${dash} 3` : undefined}
                connectNulls
                dot={{ r: 3 }}
                activeDot={{ r: 5 }}
              />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>
      <Flex wrap gap={12} justify="center" aria-label="Кошельки на графике">
        {lines.map(({ id, name, color, dash }) => (
          <Flex key={id} align="center" gap={6}>
            <span
              aria-hidden="true"
              style={{ width: 16, borderTop: `2px ${dash ? "dashed" : "solid"} ${color}` }}
            />
            <Typography.Text>{name}</Typography.Text>
          </Flex>
        ))}
      </Flex>
    </Flex>
  );
}
