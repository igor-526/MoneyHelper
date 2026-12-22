import { Alert, Button, Flex, Spin, Typography } from "antd";
import { useState } from "react";
import { FixedRateList } from "./FixedRateList";
import { useFixedRates } from "@/features/fixed-rates/hooks/useFixedRates";
import type { FixedRate } from "@/types/api/fixed-rates";
import type { Wallet } from "@/types/api/wallets";
import { EmptyState } from "@/ui";

const PAGE_SIZE = 20;

interface Props {
  wallets: Wallet[];
  currencies: { id: string; code: string }[];
  onEdit: (entry: FixedRate) => void;
}

export function FixedRateResults({ wallets, currencies, onEdit }: Props) {
  const [page, setPage] = useState(1);
  const query = useFixedRates({ limit: PAGE_SIZE, offset: (page - 1) * PAGE_SIZE });

  if (query.isPending) return <Spin aria-label="Загрузка ручных курсов" />;
  if (query.isError) return <Alert type="error" title="Не удалось загрузить ручные курсы." />;

  const lastPage = Math.max(1, Math.ceil(query.data.total / PAGE_SIZE));

  if (page > lastPage) {
    setPage(lastPage);
    return null;
  }

  return (
    <>
      {query.data.items.length === 0 ? (
        <EmptyState icon="coins" title="Нет ручных курсов" />
      ) : (
        <FixedRateList
          entries={query.data.items}
          wallets={wallets}
          currencies={currencies}
          onEdit={onEdit}
        />
      )}
      {lastPage > 1 && (
        <Flex align="center" wrap gap={8} component="nav" aria-label="Страницы ручных курсов">
          <Button disabled={page === 1} onClick={() => setPage(page - 1)}>
            Назад
          </Button>
          <Typography.Text>
            {page} из {lastPage}
          </Typography.Text>
          <Button disabled={page === lastPage} onClick={() => setPage(page + 1)}>
            Далее
          </Button>
        </Flex>
      )}
    </>
  );
}
