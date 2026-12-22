import { Button, Card, Flex, Popconfirm, Tag, theme, Tooltip, Typography } from "antd";
import { type ReactNode, useState } from "react";
import styles from "./WorkspacesSection.module.css";
import { WorkspaceForm } from "./WorkspaceForm";
import { useCurrencies } from "@/features/currencies/hooks/useCurrencies";
import { useWorkspaceActions } from "@/features/workspaces/hooks/WorkspaceActionsContext";
import { useCurrentWorkspaceId } from "@/features/workspaces/hooks/WorkspaceContext";
import { useDeleteWorkspace } from "@/features/workspaces/hooks/useDeleteWorkspace";
import { useWorkspaces } from "@/features/workspaces/hooks/useWorkspaces";
import type { Workspace } from "@/types/api/workspaces";
import { Icon } from "@/ui";

interface FormState {
  open: boolean;
  workspace?: Workspace;
}

function WorkspaceRow({
  workspace,
  isCurrent,
  onEdit,
}: {
  workspace: Workspace;
  isCurrent: boolean;
  onEdit: (workspace: Workspace) => void;
}) {
  const { token } = theme.useToken();
  const { switchWorkspace } = useWorkspaceActions();
  const deleteWorkspace = useDeleteWorkspace();
  const { data: currencies } = useCurrencies();
  const currency = currencies?.find((item) => item.id === workspace.currency_id);
  const identity = (
    <span className={styles.identity}>
      <span className={styles.name} title={workspace.name}>
        {workspace.name}
      </span>
      {currency ? <Tag style={{ marginInlineEnd: 0 }}>{currency.code}</Tag> : null}
    </span>
  );

  return (
    <Card
      size="small"
      role="group"
      aria-label={workspace.name}
      aria-current={isCurrent ? "true" : undefined}
      style={{ borderColor: isCurrent ? token.colorPrimary : undefined }}
      styles={{ body: { paddingBlock: 4, paddingInline: 8 } }}
    >
      <Flex align="center" gap={4}>
        {isCurrent ? (
          <div className={styles.current}>{identity}</div>
        ) : (
          <Button
            type="text"
            className={styles.switch}
            onClick={() => switchWorkspace(workspace.id)}
          >
            {identity}
          </Button>
        )}
        <Tooltip title="Переименовать">
          <Button
            type="text"
            aria-label="Переименовать"
            icon={<Icon name="pencil" size={16} />}
            onClick={() => onEdit(workspace)}
          />
        </Tooltip>
        <Popconfirm
          title={`Удалить воркспейс «${workspace.name}»?`}
          description="Категории и расходы здесь будут удалены. Общие кошельки, их пополнения и ручные фиксации курса сохранятся в других воркспейсах. Кошельки с последним подключением и все их данные будут удалены навсегда."
          okText="Удалить"
          okType="danger"
          cancelText="Отмена"
          onConfirm={() => deleteWorkspace.mutate(workspace.id)}
        >
          <Button
            type="text"
            danger
            aria-label="Удалить"
            title="Удалить"
            icon={<Icon name="trash-2" size={16} />}
            loading={deleteWorkspace.isPending}
          />
        </Popconfirm>
      </Flex>
    </Card>
  );
}

/** Секция управления воркспейсами в «Настройках»: переключение, создание, переименование, удаление. */
export function WorkspacesSection({ actions }: { actions?: ReactNode }) {
  const workspacesQuery = useWorkspaces();
  const currentWorkspaceId = useCurrentWorkspaceId();
  const [formState, setFormState] = useState<FormState>({ open: false });

  const openCreate = () => setFormState({ open: true, workspace: undefined });
  const openEdit = (workspace: Workspace) => setFormState({ open: true, workspace });
  const closeForm = () => setFormState({ open: false });

  const workspaces = workspacesQuery.data ?? [];

  return (
    <Card
      title={
        <Typography.Title level={4} style={{ margin: 0 }}>
          Воркспейсы
        </Typography.Title>
      }
      extra={
        <Button
          aria-label="Создать воркспейс"
          title="Создать воркспейс"
          icon={<Icon name="plus" />}
          onClick={openCreate}
        />
      }
    >
      <Flex vertical gap={12}>
        <Flex vertical gap={8}>
          {workspaces.map((workspace) => (
            <WorkspaceRow
              key={workspace.id}
              workspace={workspace}
              isCurrent={workspace.id === currentWorkspaceId}
              onEdit={openEdit}
            />
          ))}
        </Flex>
        {actions ? <div className={styles.actions}>{actions}</div> : null}
        <WorkspaceForm open={formState.open} workspace={formState.workspace} onClose={closeForm} />
      </Flex>
    </Card>
  );
}
