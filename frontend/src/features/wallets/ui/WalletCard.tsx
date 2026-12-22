import { Button, Card, Flex, Popconfirm, Tag, Tooltip, Typography } from "antd";
import { useDeleteWallet } from "@/features/wallets/hooks/useDeleteWallet";
import type { Wallet } from "@/types/api/wallets";
import { Icon } from "@/ui";

export interface WalletCardProps {
  wallet: Wallet;
  /** Код валюты кошелька; `undefined`, пока справочник валют не загружен. */
  currencyCode: string | undefined;
  onEdit: (wallet: Wallet) => void;
}

/** Сама владеет удалением (по образцу `LogoutButton`) — не получает мутацию от родителя. */
export function WalletCard({ wallet, currencyCode, onEdit }: WalletCardProps) {
  const deleteWallet = useDeleteWallet();
  const shared = (wallet.workspace_count ?? 1) > 1;
  const deleteLabel = shared ? "Отключить" : "Удалить";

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
          title={
            shared
              ? `Отключить кошелёк «${wallet.name}»?`
              : `Удалить кошелёк «${wallet.name}» и все его данные?`
          }
          description={
            shared
              ? "Будут удалены только расходы этого кошелька в текущем воркспейсе. Общие пополнения и ручные фиксации курса сохранятся."
              : "Это последнее подключение. Кошелёк, все его операции, пополнения и ручные фиксации курса будут удалены навсегда."
          }
          okText={deleteLabel}
          okType="danger"
          cancelText="Отмена"
          onConfirm={() => deleteWallet.mutate({ id: wallet.id, confirmDelete: !shared })}
        >
          <Button
            aria-label={deleteLabel}
            title={deleteLabel}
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
