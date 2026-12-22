import { Alert, Checkbox, Flex, Select, Spin, Table, Typography } from "antd";
import { useMemo, useState } from "react";
import { ExchangeRateChart } from "./ExchangeRateChart";
import { useCurrencies } from "@/features/currencies/hooks/useCurrencies";
import { useExchangeRateHistory } from "@/features/exchange-rates/hooks/useExchangeRateHistory";
import { useExchangeRates } from "@/features/exchange-rates/hooks/useExchangeRates";
import { useTags } from "@/features/tags/hooks/useTags";
import { useCurrentWorkspaceId } from "@/features/workspaces/hooks/WorkspaceContext";
import { conversionSources } from "@/lib/exchange-rates/conversionSources";
import { rateStats } from "@/lib/exchange-rates/rateStats";
import { toLocalDateTime } from "@/lib/occurredAt";
import { buildTagFilterOptions, fromTagSelectValue, toTagSelectValue } from "@/lib/tagFilter";
import type { DateRange } from "@/types/dateRange";
import type { TagFilterValue } from "@/types/tagFilter";
import { DateRangeFilter, EmptyState } from "@/ui";
import { FilterMultiSelect } from "@/ui/FilterMultiSelect";

export function RateHistoryTab() {
  const workspaceId = useCurrentWorkspaceId();
  return <WorkspaceRateHistoryTab key={workspaceId} />;
}

function WorkspaceRateHistoryTab() {
  const [dateRange, setDateRange] = useState<DateRange | null>(null);
  const [includeExcluded, setIncludeExcluded] = useState(false);
  const { data: currencies = [], isPending: currenciesPending } = useCurrencies();
  const {
    data: exchangeRates,
    isPending: exchangeRatesPending,
    isError: exchangeRatesError,
  } = useExchangeRates();
  const groups = useMemo(
    () => conversionSources(exchangeRates?.currencies ?? []),
    [exchangeRates?.currencies],
  );
  const options = currencies
    .filter(({ id }) => groups.some(({ currency }) => currency.id === id))
    .sort((left, right) => left.code.localeCompare(right.code));
  const [selectedCurrencyId, setSelectedCurrencyId] = useState<string>();
  const currencyId = options.some((currency) => currency.id === selectedCurrencyId)
    ? selectedCurrencyId
    : options[0]?.id;

  const selectedCurrency = options.find((currency) => currency.id === currencyId);
  const [selectedWalletId, setSelectedWalletId] = useState<string>();
  const [tagFilter, setTagFilter] = useState<TagFilterValue>({});
  const { data: incomeTags = [] } = useTags("income");
  const sources = groups.find(({ currency }) => currency.id === currencyId)?.sources ?? [];
  const walletId = sources.find((source) => source.walletId === selectedWalletId)?.walletId;
  const range = useMemo(
    () => ({
      includeExcluded,
      dateFrom: dateRange ? toLocalDateTime(dateRange[0].startOf("day")) : undefined,
      dateTo: dateRange ? toLocalDateTime(dateRange[1].endOf("day")) : undefined,
    }),
    [dateRange, includeExcluded],
  );
  const query = useExchangeRateHistory(currencyId, range, walletId, tagFilter);
  const quoteCode = exchangeRates?.workspace_currency.code ?? "…";
  const points = useMemo(() => query.data?.points ?? [], [query.data?.points]);
  const series = sources.flatMap(({ walletId: id, walletName: name }) => {
    const walletPoints = query.data?.wallet_points?.[id];
    return walletPoints?.length ? [{ id, name, points: walletPoints }] : [];
  });
  const stats = useMemo(() => rateStats(points), [points]);

  return (
    <Flex vertical gap={16}>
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
      {exchangeRatesPending || currenciesPending ? (
        <Spin />
      ) : exchangeRatesError && !exchangeRates ? (
        <Alert type="error" title="Не удалось загрузить источники курса." />
      ) : (
        <Flex vertical gap={16}>
          {options.length > 0 ? (
            <Flex vertical gap={4}>
              <Typography.Text strong>Валюта</Typography.Text>
              <Select
                aria-label="Валюта курса"
                value={currencyId}
                onChange={(id: string) => {
                  setSelectedCurrencyId(id);
                  setSelectedWalletId(undefined);
                }}
                options={options.map((currency) => ({
                  value: currency.id,
                  label: `${currency.code} — ${currency.name}`,
                }))}
              />
            </Flex>
          ) : null}
          {sources.length > 0 && (
            <Flex vertical gap={4}>
              <Typography.Text strong>Кошелёк</Typography.Text>
              <Select
                aria-label="Кошелёк"
                placeholder="Все кошельки"
                allowClear
                value={walletId}
                onChange={setSelectedWalletId}
                options={sources.map(({ walletId: value, walletName: label }) => ({
                  value,
                  label,
                }))}
              />
            </Flex>
          )}
          {options.length > 0 ? (
            <FilterMultiSelect
              label="Теги"
              value={toTagSelectValue(tagFilter)}
              options={buildTagFilterOptions(incomeTags)}
              onChange={(selected) => setTagFilter(fromTagSelectValue(selected))}
            />
          ) : null}
          {options.length === 0 ? (
            <EmptyState icon="trending-up" title={`Нет валют для расчёта курса к ${quoteCode}`} />
          ) : query.isPending ? (
            <Spin />
          ) : points.length > 0 && selectedCurrency ? (
            <Flex vertical gap={16}>
              <ExchangeRateChart
                series={series}
                currencyCode={selectedCurrency.code}
                quoteCode={quoteCode}
              />
              <Table
                aria-label="Статистика курса"
                rowKey="label"
                pagination={false}
                size="small"
                dataSource={stats.map((item) => ({
                  ...item,
                  value: `${item.value} ${quoteCode} за 1 ${selectedCurrency.code}`,
                }))}
                columns={[
                  { title: "Показатель", dataIndex: "label" },
                  { title: "Значение", dataIndex: "value", align: "right" },
                ]}
              />
            </Flex>
          ) : (
            <EmptyState icon="trending-up" title="Нет данных о курсе за выбранный период" />
          )}
        </Flex>
      )}
    </Flex>
  );
}
