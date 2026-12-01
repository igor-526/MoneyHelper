import { Alert, Flex, Select, Spin, Typography } from "antd";
import { useState } from "react";
import { Link } from "react-router-dom";
import { useCurrentWorkspaceId } from "@/features/workspaces/WorkspaceContext";
import { ConversionFields } from "./ConversionFields";
import { conversionSources } from "./conversionSources";
import { useConversionAmounts } from "./useConversionAmounts";
import { type CurrencySources, type ExchangeCurrency, useExchangeRates } from "./useExchangeRates";
import styles from "./ExchangeRatesPage.module.css";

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

export function ExchangeRatesPage() {
  const workspaceId = useCurrentWorkspaceId();
  const { data, isPending, isError } = useExchangeRates();

  return (
    <Flex vertical gap={16}>
      <Typography.Title level={3} style={{ margin: 0 }}>
        Курс
      </Typography.Title>
      <Link
        to="/exchange-rates/fixed-rates"
        style={{
          display: "inline-flex",
          alignItems: "center",
          alignSelf: "flex-start",
          minHeight: 44,
        }}
      >
        Ручные курсы
      </Link>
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
