import { Alert, Badge, Button, Flex, Spin, Table, Typography } from "antd";
import { useMemo, useState } from "react";
import { AnalyticsFiltersPopup } from "./AnalyticsFiltersPopup";
import { SpendingChart } from "./SpendingChart";
import type { AnalyticsModeProps } from "./analyticsModes";
import { useAnalytics } from "@/features/analytics/hooks/useAnalytics";
import { useCurrencies } from "@/features/currencies/hooks/useCurrencies";
import { useCurrentWorkspace } from "@/features/workspaces/hooks/useCurrentWorkspace";
import { countAnalyticsFilters } from "@/lib/analytics/analyticsFilters";
import {
  buildDailySpending,
  spendingChartSeries,
  totalSpending,
} from "@/lib/analytics/dailySpending";
import { spendingStats } from "@/lib/analytics/spendingStats";
import { unconvertedMessage } from "@/lib/analytics/unconvertedMessage";
import { formatAmount } from "@/lib/moneyInput";
import type { AnalyticsDirection } from "@/types/api/analytics";
import { EmptyState, Icon } from "@/ui";

const DAILY_MODE_COPY: Record<
  AnalyticsDirection,
  { fallbackTitle: string; statsAriaLabel: string; emptyTitle: string }
> = {
  expense: {
    fallbackTitle: "Траты по дням",
    statsAriaLabel: "Статистика дневных трат",
    emptyTitle: "Нет расходов за выбранный период",
  },
  income: {
    fallbackTitle: "Пополнения по дням",
    statsAriaLabel: "Статистика дневных пополнений",
    emptyTitle: "Нет пополнений за выбранный период",
  },
};

/** Режим «Трата» / «Пополнения»: график операций по дням в валюте воркспейса; фильтры — в окне. */
export function SpendingMode({ direction, range, filters, onFiltersChange }: AnalyticsModeProps) {
  const [filtersOpen, setFiltersOpen] = useState(false);
  const copy = DAILY_MODE_COPY[direction];

  const query = useAnalytics({
    ...range,
    groupBy: "day",
    type: direction,
    walletIds: filters.walletIds,
    categoryIds: filters.categoryIds,
    tags: filters.tags,
    untagged: filters.untagged,
  });
  const { data: currencies = [] } = useCurrencies();
  const workspace = useCurrentWorkspace();

  const currencyCode =
    currencies.find((currency) => currency.id === workspace?.currency_id)?.code ?? "…";
  const series = useMemo(
    () => buildDailySpending(query.data?.buckets ?? [], range, direction),
    [query.data, range, direction],
  );
  const unconvertedCodes = (query.data?.unconverted_currencies ?? []).map(
    (id) => currencies.find((currency) => currency.id === id)?.code ?? "…",
  );
  const hasItems = (query.data?.buckets ?? []).length > 0;
  const stats = useMemo(() => spendingStats(series), [series]);

  return (
    <Flex vertical gap={16}>
      <Flex align="center" justify="space-between" gap={8}>
        <Typography.Text strong>
          {query.isSuccess && hasItems
            ? `Всего: ${formatAmount(totalSpending(series))} ${currencyCode}`
            : copy.fallbackTitle}
        </Typography.Text>
        <Badge count={countAnalyticsFilters(filters)} size="small">
          <Button
            aria-label="Фильтры"
            title="Фильтры"
            icon={<Icon name="funnel" />}
            style={{ width: 44, minWidth: 44, height: 44, flex: "none" }}
            onClick={() => setFiltersOpen(true)}
          />
        </Badge>
      </Flex>
      {unconvertedCodes.length > 0 ? (
        <Alert type="warning" title={unconvertedMessage(unconvertedCodes, currencyCode)} />
      ) : null}
      {query.isPending ? (
        <Spin />
      ) : hasItems ? (
        <Flex vertical gap={16}>
          <SpendingChart
            direction={direction}
            series={spendingChartSeries(query.data?.buckets ?? [], direction)}
            currencyCode={currencyCode}
          />
          <Table
            aria-label={copy.statsAriaLabel}
            rowKey="label"
            pagination={false}
            size="small"
            dataSource={stats.map((item) => ({
              ...item,
              value: `${item.value} ${currencyCode}`,
            }))}
            columns={[
              { title: "Показатель", dataIndex: "label" },
              { title: "Значение", dataIndex: "value", align: "right" },
            ]}
          />
        </Flex>
      ) : (
        <EmptyState icon="trending-up" title={copy.emptyTitle} />
      )}
      <AnalyticsFiltersPopup
        open={filtersOpen}
        onClose={() => setFiltersOpen(false)}
        value={filters}
        categoryType={direction}
        onApply={onFiltersChange}
      />
    </Flex>
  );
}
