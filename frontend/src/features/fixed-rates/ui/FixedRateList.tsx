import { Button, Card, Flex, Typography } from "antd";
import { formatAmount } from "@/lib/moneyInput";
import type { FixedRate } from "@/types/api/fixed-rates";
import type { Wallet } from "@/types/api/wallets";

interface Props {
  entries: FixedRate[];
  wallets: Wallet[];
  currencies: { id: string; code: string }[];
  onEdit: (entry: FixedRate) => void;
}

export function FixedRateList({ entries, wallets, currencies, onEdit }: Props) {
  const walletById = new Map(wallets.map((wallet) => [wallet.id, wallet]));
  const codeById = new Map(currencies.map(({ id, code }) => [id, code]));

  return (
    <Flex vertical gap={8} role="list" aria-label="Записи ручных курсов">
      {entries.map((entry) => {
        const wallet = walletById.get(entry.wallet_id);
        const source = wallet && codeById.get(wallet.currency_id);
        const target = codeById.get(entry.target_currency_id);
        const date = entry.occurred_at.slice(0, 10).split("-").reverse().join(".");
        const time = entry.occurred_at.slice(11);
        return (
          <Card key={entry.id} role="listitem" styles={{ body: { padding: 12 } }}>
            <Flex vertical gap={8}>
              <Typography.Text strong>{wallet?.name ?? "Кошелёк"}</Typography.Text>
              <Typography.Text>
                {formatAmount(entry.rate, 0)} {target ?? "…"} за 1 {source ?? "…"}
              </Typography.Text>
              <Typography.Text type="secondary">
                {date} {time}
              </Typography.Text>
              <Button onClick={() => onEdit(entry)}>Редактировать</Button>
            </Flex>
          </Card>
        );
      })}
    </Flex>
  );
}
