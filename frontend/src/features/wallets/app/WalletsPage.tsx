import { Flex, Spin, Typography } from "antd";
import { useMemo, useState } from "react";
import { useCurrencies } from "@/features/currencies/hooks/useCurrencies";
import { useWallets } from "@/features/wallets/hooks/useWallets";
import { AttachWalletForm } from "@/features/wallets/ui/AttachWalletForm";
import { WalletCard } from "@/features/wallets/ui/WalletCard";
import { WalletForm } from "@/features/wallets/ui/WalletForm";
import type { Currency } from "@/types/api/currencies";
import type { Wallet } from "@/types/api/wallets";
import { EmptyState, Icon, SplitIconButton } from "@/ui";

interface FormState {
  open: boolean;
  wallet?: Wallet;
}

export function WalletsPage() {
  const walletsQuery = useWallets();
  const currenciesQuery = useCurrencies();
  const [formState, setFormState] = useState<FormState>({ open: false });
  const [attachOpen, setAttachOpen] = useState(false);

  const currencyById = useMemo(() => {
    const map = new Map<string, Currency>();
    for (const currency of currenciesQuery.data ?? []) {
      map.set(currency.id, currency);
    }
    return map;
  }, [currenciesQuery.data]);

  const openCreate = () => setFormState({ open: true, wallet: undefined });
  const openEdit = (wallet: Wallet) => setFormState({ open: true, wallet });
  const closeForm = () => setFormState({ open: false });

  if (walletsQuery.isPending) {
    return <Spin />;
  }

  const wallets = walletsQuery.data ?? [];

  return (
    <Flex vertical gap={16}>
      <Flex justify="space-between" align="center" gap={8}>
        <Typography.Title level={3} style={{ margin: 0 }}>
          Кошельки
        </Typography.Title>
        <SplitIconButton
          label="Создать кошелёк"
          onClick={openCreate}
          menuLabel="Дополнительные действия"
          menuItems={[
            {
              key: "attach",
              label: "Подключить существующий кошелёк",
              icon: <Icon name="wallet" />,
            },
          ]}
          onMenuClick={({ key }) => {
            if (key === "attach") setAttachOpen(true);
          }}
        />
      </Flex>
      {wallets.length === 0 ? (
        <EmptyState
          icon="wallet"
          title="Кошельков пока нет"
          description="Создайте новый кошелёк или подключите существующий с помощью кнопки выше."
        />
      ) : (
        <Flex vertical gap={12}>
          {wallets.map((wallet) => (
            <WalletCard
              key={wallet.id}
              wallet={wallet}
              currencyCode={currencyById.get(wallet.currency_id)?.code}
              onEdit={openEdit}
            />
          ))}
        </Flex>
      )}
      {attachOpen ? <AttachWalletForm onClose={() => setAttachOpen(false)} /> : null}
      <WalletForm open={formState.open} wallet={formState.wallet} onClose={closeForm} />
    </Flex>
  );
}
