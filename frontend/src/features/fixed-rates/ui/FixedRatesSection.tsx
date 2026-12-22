import { Alert, Button, Flex, Spin, Typography } from "antd";
import { useState } from "react";
import { FixedRateForm } from "./FixedRateForm";
import { FixedRateResults } from "./FixedRateResults";
import { useCurrencies } from "@/features/currencies/hooks/useCurrencies";
import { useWallets } from "@/features/wallets/hooks/useWallets";
import { useCurrentWorkspaceId } from "@/features/workspaces/hooks/WorkspaceContext";
import { useCurrentWorkspace } from "@/features/workspaces/hooks/useCurrentWorkspace";
import type { FixedRate } from "@/types/api/fixed-rates";

export function FixedRatesSection() {
  const workspaceId = useCurrentWorkspaceId();
  return <WorkspaceFixedRatesSection key={workspaceId} />;
}

function WorkspaceFixedRatesSection() {
  const workspace = useCurrentWorkspace();
  const wallets = useWallets();
  const currencies = useCurrencies();
  const [entry, setEntry] = useState<FixedRate | "new">();

  const foreignCurrencies = (currencies.data ?? []).filter(
    ({ id }) => id !== workspace?.currency_id,
  );
  const foreignWallets = (wallets.data ?? []).filter(
    ({ currency_id }) => currency_id !== workspace?.currency_id,
  );
  const canCreate = foreignCurrencies.length > 1 && foreignWallets.length > 0;

  return (
    <Flex vertical gap={16}>
      {wallets.isError || currencies.isError ? (
        <Alert type="error" title="Не удалось загрузить кошельки или валюты." />
      ) : wallets.isPending || currencies.isPending ? (
        <Spin aria-label="Загрузка кошельков и валют" />
      ) : (
        <>
          <Button type="primary" disabled={!canCreate} onClick={() => setEntry("new")}>
            Добавить курс
          </Button>
          {!canCreate && (
            <Typography.Text type="secondary">
              Для ручного курса нужен кошелёк и две разные валюты, отличные от основной.
            </Typography.Text>
          )}
          <FixedRateResults
            wallets={foreignWallets}
            currencies={foreignCurrencies}
            onEdit={setEntry}
          />
          {entry && (
            <FixedRateForm
              entry={entry === "new" ? undefined : entry}
              wallets={foreignWallets}
              currencies={foreignCurrencies}
              onClose={() => setEntry(undefined)}
            />
          )}
        </>
      )}
    </Flex>
  );
}
