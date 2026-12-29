import { Alert, Badge, Button, Flex, Segmented, Select, Spin, Table, Typography } from "antd";
import { useEffect, useMemo, useRef, useState } from "react";
import { AnalyticsFiltersPopup } from "./AnalyticsFiltersPopup";
import { PriceChart } from "./PriceChart";
import { SpendingChart } from "./SpendingChart";
import type { AnalyticsModeProps } from "./analyticsModes";
import { useAnalytics } from "@/features/analytics/hooks/useAnalytics";
import { usePositionAnalytics } from "@/features/analytics/hooks/usePositionAnalytics";
import { useSelectedProductLabels } from "@/features/analytics/hooks/useSelectedProductLabels";
import { useCurrencies } from "@/features/currencies/hooks/useCurrencies";
import { useCurrentWorkspace } from "@/features/workspaces/hooks/useCurrentWorkspace";
import { useIsMobile } from "@/hooks/useIsMobile";
import { useToast } from "@/hooks/useToast";
import { countAnalyticsFilters, hasProductFilter } from "@/lib/analytics/analyticsFilters";
import {
  buildDailySpending,
  spendingChartSeries,
  totalSpending,
} from "@/lib/analytics/dailySpending";
import { priceStats, productCaption, unpricedCaption } from "@/lib/analytics/priceStats";
import { spendingStats } from "@/lib/analytics/spendingStats";
import { unconvertedMessage } from "@/lib/analytics/unconvertedMessage";
import { formatAmount } from "@/lib/moneyInput";
import type { AnalyticsDirection, PositionAnalyticsMode } from "@/types/api/analytics";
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
  const [productView, setProductView] = useState<PositionAnalyticsMode>("sum");
  const [chosenUnit, setChosenUnit] = useState<{ scope: string; kind: string }>();
  const copy = DAILY_MODE_COPY[direction];
  const productsEnabled = direction === "expense" && hasProductFilter(filters);
  const toast = useToast();
  const isMobile = useIsMobile();
  const handledMissing = useRef("");

  const query = useAnalytics(
    {
      ...range,
      groupBy: "day",
      type: direction,
      walletIds: filters.walletIds,
      categoryIds: filters.categoryIds,
      tags: filters.tags,
      untagged: filters.untagged,
    },
    !productsEnabled,
  );
  const selection = {
    ...range,
    productIds: filters.productIds,
    productGroupIds: filters.productGroupIds,
    walletIds: filters.walletIds,
    categoryIds: filters.categoryIds,
    tags: filters.tags,
    untagged: filters.untagged,
  };
  // Выбранная величина действует только для того же отбора: в новом её может не оказаться.
  const scope = JSON.stringify(selection);
  const unitKind =
    productView === "price" && chosenUnit?.scope === scope ? chosenUnit.kind : undefined;
  const positionsQuery = usePositionAnalytics(
    { ...selection, mode: productView, unitKind },
    productsEnabled,
  );
  const { data: currencies = [] } = useCurrencies();
  const workspace = useCurrentWorkspace();
  const labels = useSelectedProductLabels(
    productsEnabled ? (filters.productIds ?? []) : [],
    productsEnabled ? (filters.productGroupIds ?? []) : [],
  );

  useEffect(() => {
    const missing = positionsQuery.data?.missing_ids ?? [];
    const selected = new Set([...(filters.productIds ?? []), ...(filters.productGroupIds ?? [])]);
    const stale = missing.filter((id) => selected.has(id));
    if (!productsEnabled || stale.length === 0) {
      handledMissing.current = "";
      return;
    }
    const key = stale.slice().sort().join(",");
    if (handledMissing.current === key) return;
    handledMissing.current = key;
    const missingSet = new Set(stale);
    const productIds = filters.productIds?.filter((id) => !missingSet.has(id));
    const productGroupIds = filters.productGroupIds?.filter((id) => !missingSet.has(id));
    onFiltersChange({
      ...filters,
      productIds: productIds && productIds.length > 0 ? productIds : undefined,
      productGroupIds: productGroupIds && productGroupIds.length > 0 ? productGroupIds : undefined,
    });
    toast.warning("Часть выбора товаров больше не существует");
  }, [filters, onFiltersChange, positionsQuery.data?.missing_ids, productsEnabled, toast]);

  const active = productsEnabled ? positionsQuery : query;
  const currencyCode =
    currencies.find((currency) => currency.id === workspace?.currency_id)?.code ?? "…";
  const buckets = useMemo(
    () => (productsEnabled ? (positionsQuery.data?.buckets ?? []) : (query.data?.buckets ?? [])),
    [positionsQuery.data?.buckets, productsEnabled, query.data?.buckets],
  );
  const series = useMemo(
    () => buildDailySpending(buckets, range, direction),
    [buckets, range, direction],
  );
  const unconvertedCodes = (
    (productsEnabled
      ? positionsQuery.data?.unconverted_currencies
      : query.data?.unconverted_currencies) ?? []
  ).map((id) => currencies.find((currency) => currency.id === id)?.code ?? "…");
  const hasItems = productsEnabled
    ? productView === "sum"
      ? buckets.length > 0
      : (positionsQuery.data?.points ?? []).length > 0
    : (query.data?.buckets ?? []).length > 0;
  const stats = useMemo(() => spendingStats(series), [series]);
  const availableKinds = positionsQuery.data?.available_unit_kinds ?? [];
  const pricePoints = positionsQuery.data?.points ?? [];
  const totals = positionsQuery.data?.totals;
  const unpricedWithoutUnit = positionsQuery.data?.unpriced_without_unit ?? 0;
  const unpricedOtherUnit = positionsQuery.data?.unpriced_other_unit ?? 0;
  const unpriced = unpricedCaption(unpricedWithoutUnit, unpricedOtherUnit);
  const unit = positionsQuery.data?.unit_kind ?? "ед.";
  const unitLabel = `${currencyCode}/${unit}`;
  const priceRows = totals ? priceStats(totals, unitLabel) : [];
  const priceUnavailable = pricePoints.length === 0 && unpricedWithoutUnit + unpricedOtherUnit > 0;

  return (
    <Flex vertical gap={16}>
      <Flex align="center" justify="space-between" gap={8}>
        {productsEnabled ? (
          <Flex vertical style={{ minWidth: 0, overflowWrap: "anywhere" }}>
            <Typography.Text strong>{productCaption(labels)}</Typography.Text>
            {productView === "sum" && active.isSuccess && hasItems ? (
              <Typography.Text type="secondary">
                {`Всего: ${formatAmount(totalSpending(series))} ${currencyCode}`}
              </Typography.Text>
            ) : null}
          </Flex>
        ) : (
          <Typography.Text strong>
            {active.isSuccess && hasItems
              ? `Всего: ${formatAmount(totalSpending(series))} ${currencyCode}`
              : copy.fallbackTitle}
          </Typography.Text>
        )}
        <Badge
          count={countAnalyticsFilters(filters, { includeProducts: direction === "expense" })}
          size="small"
        >
          <Button
            aria-label="Фильтры"
            title="Фильтры"
            icon={<Icon name="funnel" />}
            style={{ width: 44, minWidth: 44, height: 44, flex: "none" }}
            onClick={() => setFiltersOpen(true)}
          />
        </Badge>
      </Flex>
      {productsEnabled ? (
        <Flex wrap gap={8} align="center">
          <Segmented
            aria-label="Сумма или цена"
            value={productView}
            options={[
              { label: "Сумма", value: "sum" },
              { label: "Цена", value: "price" },
            ]}
            onChange={(value) => setProductView(value as PositionAnalyticsMode)}
            style={{ minHeight: 44 }}
          />
          {productView === "price" && availableKinds.length > 1 ? (
            <Select
              aria-label="Единица измерения"
              value={unitKind ?? positionsQuery.data?.unit_kind ?? undefined}
              options={availableKinds.map((item) => ({
                value: item.unit_kind,
                label: `${item.unit_label} (${item.position_count})`,
              }))}
              onChange={(kind: string) => setChosenUnit({ scope, kind })}
              popupMatchSelectWidth={false}
              style={{ minWidth: 120, maxWidth: "100%", minHeight: 44 }}
            />
          ) : null}
        </Flex>
      ) : null}
      {unconvertedCodes.length > 0 ? (
        <Alert type="warning" title={unconvertedMessage(unconvertedCodes, currencyCode)} />
      ) : null}
      {active.isPending ? (
        <Spin />
      ) : productsEnabled && productView === "price" && priceUnavailable ? (
        <EmptyState
          icon="trending-up"
          title="Нет позиций с единицей измерения, цену посчитать нельзя"
          description="Переключитесь на «Сумму», чтобы увидеть траты по выбранным товарам."
        />
      ) : hasItems ? (
        productsEnabled && productView === "price" ? (
          <Flex vertical gap={16}>
            <PriceChart
              points={pricePoints}
              range={range}
              currencyCode={currencyCode}
              unit={unit}
            />
            {priceRows.length > 0 ? (
              isMobile ? (
                <Flex vertical gap={8} role="list" aria-label="Итоги цены">
                  {priceRows.map(({ label, value }) => (
                    <Flex key={label} role="listitem" justify="space-between" gap={8}>
                      <Typography.Text>{label}</Typography.Text>
                      <Typography.Text style={{ textAlign: "right" }}>{value}</Typography.Text>
                    </Flex>
                  ))}
                </Flex>
              ) : (
                <Table
                  aria-label="Итоги цены"
                  rowKey="label"
                  pagination={false}
                  size="small"
                  dataSource={priceRows}
                  columns={[
                    { title: "Показатель", dataIndex: "label" },
                    { title: "Значение", dataIndex: "value", align: "right" },
                  ]}
                />
              )
            ) : null}
            {unpriced ? <Typography.Text type="secondary">{unpriced}</Typography.Text> : null}
          </Flex>
        ) : (
          <Flex vertical gap={16}>
            <SpendingChart
              direction={direction}
              series={spendingChartSeries(buckets, direction)}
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
        )
      ) : (
        <EmptyState
          icon="trending-up"
          title={productsEnabled ? "За выбранный период покупок нет" : copy.emptyTitle}
        />
      )}
      <AnalyticsFiltersPopup
        open={filtersOpen}
        onClose={() => setFiltersOpen(false)}
        value={filters}
        categoryType={direction}
        showProducts={direction === "expense"}
        onApply={onFiltersChange}
      />
    </Flex>
  );
}
