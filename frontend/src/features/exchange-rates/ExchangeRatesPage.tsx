import { Alert, Flex, Select, Spin, Typography } from "antd";
import { useState } from "react";
import { useCurrentWorkspaceId } from "@/features/workspaces/WorkspaceContext";
import { ConversionFields } from "./ConversionFields";
import { type CurrencySources, useExchangeRates } from "./useExchangeRates";
import styles from "./ExchangeRatesPage.module.css";

function ExchangeRatesForm({
  currencies,
  workspaceCode,
}: {
  currencies: CurrencySources[];
  workspaceCode: string;
}) {
  const [selection, setSelection] = useState<{ currencyId?: string; walletId?: string }>({});
  const group = currencies.find(({ currency }) => currency.id === selection.currencyId);
  const wallet = group?.wallets.find(({ id }) => id === selection.walletId);

  if (!currencies.length) {
    return (
      <Typography.Paragraph>
        Добавьте кошелёк в валюте, отличной от {workspaceCode}, чтобы пересчитывать суммы.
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
            options={currencies.map(({ currency }) => ({
              value: currency.id,
              label: currency.code,
            }))}
            value={group?.currency.id}
            onChange={(currencyId: string) => setSelection({ currencyId })}
          />
        </Flex>
        <Flex vertical gap={8}>
          <Typography.Text>Источник курса</Typography.Text>
          <Select
            aria-label="Источник курса"
            placeholder="Выберите кошелёк"
            disabled={!group}
            options={group?.wallets.map(({ id, name }) => ({ value: id, label: name }))}
            value={wallet?.id}
            onChange={(walletId: string) =>
              setSelection({ currencyId: group?.currency.id, walletId })
            }
          />
        </Flex>
      </div>
      {group && wallet && (
        <>
          {wallet.rate === null && (
            <Alert
              type="info"
              title="Добавьте хотя бы одно пополнение этого кошелька, чтобы определить курс."
            />
          )}
          <ConversionFields
            key={wallet.id}
            walletCode={group.currency.code}
            workspaceCode={workspaceCode}
            rate={wallet.rate}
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
      {isPending && <Spin aria-label="Загрузка источников курса" />}
      {isError && !data && <Alert type="error" title="Не удалось загрузить источники курса." />}
      {data && (
        <ExchangeRatesForm
          key={workspaceId}
          currencies={data.currencies}
          workspaceCode={data.workspace_currency.code}
        />
      )}
    </Flex>
  );
}
