import { Flex, Select, Spin, Table, Typography } from "antd";
import { useMemo, useState } from "react";
import { useWallets } from "@/features/wallets/useWallets";
import { useCurrentWorkspace } from "@/features/workspaces/useCurrentWorkspace";
import { EmptyState, useCurrencies } from "@/shared/ui";
import type { AnalyticsRange } from "./Analytics";
import { ExchangeRateChart } from "./ExchangeRateChart";
import { rateCurrencies } from "./rateCurrencies";
import { rateStats } from "./rateStats";
import { useExchangeRateHistory } from "./useExchangeRateHistory";

export function RateMode({ range }: { range: AnalyticsRange }) {
  const workspace = useCurrentWorkspace();
  return (
    <WorkspaceRateMode
      key={workspace?.id}
      workspaceCurrencyId={workspace?.currency_id}
      range={range}
    />
  );
}

function WorkspaceRateMode({
  range,
  workspaceCurrencyId,
}: {
  range: AnalyticsRange;
  workspaceCurrencyId: string | undefined;
}) {
  const { data: wallets = [], isPending: walletsPending } = useWallets();
  const { data: currencies = [], isPending: currenciesPending } = useCurrencies();
  const [selectedQuoteId, setSelectedQuoteId] = useState<string>();
  const quoteOptions = currencies.filter(
    (currency) => currency.id === workspaceCurrencyId || currency.code === "RUB",
  );
  const quoteId = quoteOptions.some((currency) => currency.id === selectedQuoteId)
    ? selectedQuoteId
    : workspaceCurrencyId;
  const options = useMemo(
    () => rateCurrencies(workspaceCurrencyId, wallets, currencies, quoteId),
    [workspaceCurrencyId, wallets, currencies, quoteId],
  );
  const [selectedCurrencyId, setSelectedCurrencyId] = useState<string>();
  const currencyId = options.some((currency) => currency.id === selectedCurrencyId)
    ? selectedCurrencyId
    : options[0]?.id;

  const selectedCurrency = options.find((currency) => currency.id === currencyId);
  const query = useExchangeRateHistory(quoteId ? currencyId : undefined, range, quoteId);
  const quoteCode =
    currencies.find((currency) => currency.id === (query.data?.quote_currency_id ?? quoteId))
      ?.code ?? "…";
  const points = useMemo(() => query.data?.points ?? [], [query.data?.points]);
  const series = wallets.flatMap((wallet) => {
    const walletPoints = query.data?.wallet_points?.[wallet.id];
    return walletPoints?.length ? [{ id: wallet.id, name: wallet.name, points: walletPoints }] : [];
  });
  const stats = useMemo(() => rateStats(points), [points]);
  const isLoadingOptions = walletsPending || currenciesPending;

  if (isLoadingOptions) return <Spin />;

  return (
    <Flex vertical gap={16}>
      {quoteOptions.length > 1 ? (
        <Flex vertical gap={4}>
          <Typography.Text strong>Валюта котировки</Typography.Text>
          <Select
            aria-label="Валюта котировки"
            value={quoteId}
            onChange={setSelectedQuoteId}
            options={quoteOptions.map((currency) => ({
              value: currency.id,
              label: `${currency.code} — ${currency.name}`,
            }))}
          />
        </Flex>
      ) : null}
      {options.length > 0 ? (
        <Flex vertical gap={4}>
          <Typography.Text strong>Валюта</Typography.Text>
          <Select
            aria-label="Валюта курса"
            value={currencyId}
            onChange={setSelectedCurrencyId}
            options={options.map((currency) => ({
              value: currency.id,
              label: `${currency.code} — ${currency.name}`,
            }))}
          />
        </Flex>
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
  );
}
