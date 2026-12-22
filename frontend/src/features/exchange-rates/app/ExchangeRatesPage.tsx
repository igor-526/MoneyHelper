import { Flex, Typography } from "antd";
import { useSearchParams } from "react-router-dom";
import {
  EXCHANGE_RATE_TABS,
  findExchangeRateTab,
} from "@/features/exchange-rates/ui/exchangeRateTabs";
import { PageTabs } from "@/ui";

const TAB_PARAM = "tab";

export function ExchangeRatesPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const tab = findExchangeRateTab(searchParams.get(TAB_PARAM));

  return (
    <Flex vertical gap={16}>
      <Typography.Title level={3} style={{ margin: 0 }}>
        Курс
      </Typography.Title>
      <PageTabs
        ariaLabel="Раздел курса"
        options={EXCHANGE_RATE_TABS.map((item) => ({ value: item.key, label: item.label }))}
        value={tab.key}
        onChange={(key) => setSearchParams({ [TAB_PARAM]: key }, { replace: true })}
      />
      <tab.Panel />
    </Flex>
  );
}
