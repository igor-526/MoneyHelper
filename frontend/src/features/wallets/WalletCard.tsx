import { Button, Card, Flex, Popconfirm, Tag, Tooltip, Typography } from "antd";
import { Icon } from "@/shared/ui";
import type { Wallet } from "./Wallet";
import { useDeleteWallet } from "./useDeleteWallet";

export interface WalletCardProps {
  wallet: Wallet;
  /** Код валюты кошелька; `undefined`, пока справочник валют не загружен. */
  currencyCode: string | undefined;
  onEdit: (wallet: Wallet) => void;
}

/** Сама владеет удалением (по образцу `LogoutButton`) — не получает мутацию от родителя. */
export function WalletCard({ wallet, currencyCode, onEdit }: WalletCardProps) {
  const deleteWallet = useDeleteWallet();

  return (
    <Card size="small" styles={{ body: { paddingBlock: 4 } }}>
      <Flex align="center" gap={8}>
        <Icon name={wallet.icon} />
        <Typography.Text strong ellipsis title={wallet.name} style={{ flex: 1, minWidth: 0 }}>
          {wallet.name}
        </Typography.Text>
        {currencyCode !== undefined ? (
          <Tag style={{ marginInlineEnd: 0 }}>{currencyCode}</Tag>
        ) : null}
        <Tooltip title="Редактировать">
          <Button
            aria-label="Редактировать"
            icon={<Icon name="pencil" size={16} />}
            type="text"
            onClick={() => onEdit(wallet)}
          />
        </Tooltip>
        <Popconfirm
          title={`Удалить кошелёк «${wallet.name}»?`}
          okText="Удалить"
          okType="danger"
          cancelText="Отмена"
          onConfirm={() => deleteWallet.mutate(wallet.id)}
        >
          <Button
            aria-label="Удалить"
            title="Удалить"
            icon={<Icon name="trash-2" size={16} />}
            type="text"
            danger
            loading={deleteWallet.isPending}
          />
        </Popconfirm>
      </Flex>
    </Card>
  );
}
