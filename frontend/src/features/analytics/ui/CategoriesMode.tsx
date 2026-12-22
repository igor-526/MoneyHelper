import { Alert, Badge, Button, Flex, Segmented, Spin } from "antd";
import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { AnalyticsFiltersPopup } from "./AnalyticsFiltersPopup";
import { CategoryList } from "./CategoryList";
import { CategoryPie } from "./CategoryPie";
import type { AnalyticsModeProps } from "./analyticsModes";
import { useAnalytics } from "@/features/analytics/hooks/useAnalytics";
import { useCategories } from "@/features/categories/hooks/useCategories";
import { useCurrencies } from "@/features/currencies/hooks/useCurrencies";
import { useCurrentWorkspace } from "@/features/workspaces/hooks/useCurrentWorkspace";
import { countAnalyticsFilters } from "@/lib/analytics/analyticsFilters";
import {
  buildTransactionsUrl,
  type CategoryDrilldownTarget,
  resolveDrilldownCategoryIds,
} from "@/lib/analytics/analyticsNavigation";
import {
  buildCategoryGroups,
  type SortDirection,
  sortRows,
  totalAmount,
} from "@/lib/analytics/categoryRows";
import { unconvertedMessage } from "@/lib/analytics/unconvertedMessage";
import type { AnalyticsDirection } from "@/types/api/analytics";
import { EmptyState, Icon } from "@/ui";

type View = "list" | "chart";

const VIEW_OPTIONS: { label: string; value: View }[] = [
  { label: "Список", value: "list" },
  { label: "Диаграмма", value: "chart" },
];

const SORT_LABELS: Record<SortDirection, string> = {
  desc: "Сначала большие",
  asc: "Сначала меньшие",
};

const EMPTY_TITLES: Record<AnalyticsDirection, string> = {
  expense: "Нет расходов за выбранный период",
  income: "Нет пополнений за выбранный период",
};

const SQUARE_BUTTON_STYLE = { width: 44, minWidth: 44, height: 44, flex: "none" } as const;

/** Режим «Категории»: расходы или пополнения по категориям в валюте воркспейса. */
export function CategoriesMode({
  direction,
  range,
  dateRange,
  filters,
  onFiltersChange,
}: AnalyticsModeProps) {
  const navigate = useNavigate();
  const [view, setView] = useState<View>("list");
  const [sortDirection, setSortDirection] = useState<SortDirection>("desc");
  const [filtersOpen, setFiltersOpen] = useState(false);

  const query = useAnalytics({
    ...range,
    groupBy: "category",
    type: direction,
    walletIds: filters.walletIds,
    categoryIds: filters.categoryIds,
    tags: filters.tags,
    untagged: filters.untagged,
  });
  const categories = useCategories(direction);
  const { data: currencies = [] } = useCurrencies();
  const workspace = useCurrentWorkspace();

  const currencyCode =
    currencies.find((currency) => currency.id === workspace?.currency_id)?.code ?? "…";
  const groups = useMemo(
    () => buildCategoryGroups(query.data?.buckets ?? [], categories.data ?? [], direction),
    [query.data, categories.data, direction],
  );
  const total = totalAmount(groups);
  const unconvertedCodes = (query.data?.unconverted_currencies ?? []).map(
    (id) => currencies.find((currency) => currency.id === id)?.code ?? "…",
  );

  const handleSelect = (target: CategoryDrilldownTarget) => {
    const categoryIds = resolveDrilldownCategoryIds(
      target,
      categories.data ?? [],
      filters.categoryIds,
    );
    navigate(
      buildTransactionsUrl({
        direction,
        categoryIds,
        walletIds: filters.walletIds,
        tags: filters.tags,
        untagged: filters.untagged,
        dateRange,
      }),
    );
  };

  if (query.isPending || categories.isPending) return <Spin />;

  return (
    <Flex vertical gap={16}>
      {unconvertedCodes.length > 0 ? (
        <Alert type="warning" title={unconvertedMessage(unconvertedCodes, currencyCode)} />
      ) : null}
      <Flex align="center" gap={8}>
        <Segmented
          aria-label="Представление"
          options={VIEW_OPTIONS}
          value={view}
          onChange={setView}
          block
          style={{ flex: 1, minWidth: 0 }}
        />
        <Button
          aria-label={SORT_LABELS[sortDirection]}
          title={SORT_LABELS[sortDirection]}
          icon={
            <Icon
              name={sortDirection === "desc" ? "arrow-down-wide-narrow" : "arrow-up-narrow-wide"}
            />
          }
          disabled={view === "chart"}
          style={SQUARE_BUTTON_STYLE}
          onClick={() => setSortDirection(sortDirection === "desc" ? "asc" : "desc")}
        />
        <Badge count={countAnalyticsFilters(filters)} size="small">
          <Button
            aria-label="Фильтры"
            title="Фильтры"
            icon={<Icon name="funnel" />}
            style={SQUARE_BUTTON_STYLE}
            onClick={() => setFiltersOpen(true)}
          />
        </Badge>
      </Flex>
      {groups.length === 0 ? (
        <EmptyState icon="trending-up" title={EMPTY_TITLES[direction]} />
      ) : view === "list" ? (
        <CategoryList
          direction={direction}
          groups={sortRows(groups, sortDirection)}
          total={total}
          currencyCode={currencyCode}
          onSelectCategory={handleSelect}
        />
      ) : (
        <CategoryPie
          direction={direction}
          rows={groups}
          total={total}
          currencyCode={currencyCode}
          onSelectSlice={handleSelect}
        />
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
