import { Checkbox, Flex, Typography } from "antd";
import { useState } from "react";
import {
  ANALYTICS_DIRECTIONS,
  ANALYTICS_MODES,
  type AnalyticsModeKey,
  DEFAULT_ANALYTICS_DIRECTION,
  DEFAULT_ANALYTICS_MODE,
} from "@/features/analytics/ui/analyticsModes";
import {
  type AnalyticsFilterState,
  EMPTY_ANALYTICS_FILTERS,
} from "@/lib/analytics/analyticsFilters";
import { toLocalDateTime } from "@/lib/occurredAt";
import type { AnalyticsDirection } from "@/types/api/analytics";
import type { DateRange } from "@/types/dateRange";
import { DateRangeFilter, PageTabs } from "@/ui";

type FiltersByScope = Record<AnalyticsDirection, Record<AnalyticsModeKey, AnalyticsFilterState>>;

const INITIAL_FILTERS: FiltersByScope = {
  expense: { categories: EMPTY_ANALYTICS_FILTERS, spending: EMPTY_ANALYTICS_FILTERS },
  income: { categories: EMPTY_ANALYTICS_FILTERS, spending: EMPTY_ANALYTICS_FILTERS },
};

export function AnalyticsPage() {
  const [direction, setDirection] = useState<AnalyticsDirection>(DEFAULT_ANALYTICS_DIRECTION);
  const [modeKey, setModeKey] = useState<AnalyticsModeKey>(DEFAULT_ANALYTICS_MODE.key);
  const [includeExcluded, setIncludeExcluded] = useState(false);
  const [dateRange, setDateRange] = useState<DateRange | null>(null);
  const [filtersByScope, setFiltersByScope] = useState<FiltersByScope>(INITIAL_FILTERS);
  const mode = ANALYTICS_MODES.find((item) => item.key === modeKey) ?? DEFAULT_ANALYTICS_MODE;

  return (
    <Flex vertical gap={16}>
      <Typography.Title level={3} style={{ margin: 0 }}>
        Аналитика
      </Typography.Title>
      <PageTabs
        ariaLabel="Направление"
        options={ANALYTICS_DIRECTIONS}
        value={direction}
        onChange={setDirection}
      />
      <PageTabs
        ariaLabel="Режим"
        options={ANALYTICS_MODES.map((item) => ({
          label: item.labels[direction],
          value: item.key,
        }))}
        value={modeKey}
        onChange={setModeKey}
      />
      <DateRangeFilter value={dateRange} onChange={setDateRange} />
      <Checkbox
        style={{ minHeight: 44, alignItems: "center" }}
        checked={includeExcluded}
        onChange={(event) => setIncludeExcluded(event.target.checked)}
      >
        Включать операции «Не участвует в аналитике»
      </Checkbox>
      <Typography.Text type="secondary">
        {dateRange === null ? "Весь период" : "Выбранный период"}
      </Typography.Text>
      <mode.Panel
        direction={direction}
        range={{
          includeExcluded,
          dateFrom: dateRange ? toLocalDateTime(dateRange[0].startOf("day")) : undefined,
          dateTo: dateRange ? toLocalDateTime(dateRange[1].endOf("day")) : undefined,
        }}
        dateRange={dateRange}
        filters={filtersByScope[direction][mode.key]}
        onFiltersChange={(next) =>
          setFiltersByScope((prev) => ({
            ...prev,
            [direction]: { ...prev[direction], [mode.key]: next },
          }))
        }
      />
    </Flex>
  );
}
