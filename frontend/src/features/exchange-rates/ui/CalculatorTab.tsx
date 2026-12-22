import { Alert, Flex, Select, Spin, Typography } from "antd";
import { useState } from "react";
import styles from "./ExchangeRatesPage.module.css";
import { ConversionFields } from "./ConversionFields";
import { useConversionAmounts } from "@/features/exchange-rates/hooks/useConversionAmounts";
import { useExchangeRates } from "@/features/exchange-rates/hooks/useExchangeRates";
import { useCurrentWorkspaceId } from "@/features/workspaces/hooks/WorkspaceContext";
import { conversionSources } from "@/lib/exchange-rates/conversionSources";
import type { CurrencySources, ExchangeCurrency } from "@/types/api/exchange-rates";

function ExchangeRatesForm({
  currencies,
  workspaceCurrency,
}: {
  currencies: CurrencySources[];
  workspaceCurrency: ExchangeCurrency;
}) {
  const [selection, setSelection] = useState<{ currencyId?: string; sourceId?: string }>({});
  const groups = conversionSources(currencies);
  const group = groups.find(({ currency }) => currency.id === selection.currencyId);
  const source = group?.sources.find(({ id }) => id === selection.sourceId);
  const { resetAmounts, ...amounts } = useConversionAmounts(source?.ratio ?? null);

  if (!groups.length) {
    return (
      <Typography.Paragraph>
        Добавьте кошелёк в валюте, отличной от {workspaceCurrency.code}, чтобы пересчитывать суммы.
      </Typography.Paragraph>
    );
  }

  return (
    <>
      <div className={styles.selectors}>
        <Flex vertical gap={8}>
          <Typography.Text>Валюта</Typography.Text>
          <Select
            aria-label="Валюта"
            placeholder="Выберите валюту"
            options={groups.map(({ currency }) => ({
              value: currency.id,
              label: currency.code,
            }))}
            value={group?.currency.id}
            onChange={(currencyId: string) => {
              resetAmounts();
              setSelection({ currencyId });
            }}
          />
        </Flex>
        <Flex vertical gap={8}>
          <Typography.Text>Источник курса</Typography.Text>
          <Select
            aria-label="Источник курса"
            placeholder="Выберите источник"
            disabled={!group}
            options={group?.sources.map(({ id, name }) => ({ value: id, label: name }))}
            value={source?.id}
            onChange={(sourceId: string) => {
              if (source) amounts.setSelectedAmount(amounts.selectedAmount);
              setSelection({ currencyId: group?.currency.id, sourceId });
            }}
          />
        </Flex>
      </div>
      {group && source && (
        <>
          {source.ratio === null && (
            <Alert
              type="info"
              title={
                source.usesFixedRate
                  ? "Для расчёта по ручному курсу добавьте хотя бы одно пополнение этого кошелька."
                  : "Добавьте хотя бы одно пополнение этого кошелька, чтобы определить курс."
              }
            />
          )}
          {source.usesFixedRate && source.ratio && (
            <Typography.Text type="secondary">
              По ручному курсу и последнему пополнению кошелька
            </Typography.Text>
          )}
          <ConversionFields
            selectedCode={group.currency.code}
            quoteCode={workspaceCurrency.code}
            hasRate={source.ratio !== null}
            {...amounts}
          />
        </>
      )}
    </>
  );
}

export function CalculatorTab() {
  const workspaceId = useCurrentWorkspaceId();
  const { data, isPending, isError } = useExchangeRates();

  return (
    <Flex vertical gap={16}>
      {isPending && <Spin aria-label="Загрузка источников курса" />}
      {isError && !data && <Alert type="error" title="Не удалось загрузить источники курса." />}
      {data && (
        <ExchangeRatesForm
          key={workspaceId}
          currencies={data.currencies}
          workspaceCurrency={data.workspace_currency}
        />
      )}
    </Flex>
  );
}
