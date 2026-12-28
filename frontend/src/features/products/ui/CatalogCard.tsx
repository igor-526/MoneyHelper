import { Button, Card, Checkbox, Dropdown, Typography } from "antd";
import { useState, type ReactNode } from "react";
import styles from "./CatalogCard.module.css";
import { useOperationHold } from "@/features/transactions/hooks/useOperationHold";
import { Icon } from "@/ui";

export interface CatalogMenuItem {
  key: string;
  label: string;
  danger?: boolean;
}

export function ItemMenu({
  label,
  items,
  onAction,
}: {
  label: string;
  items: CatalogMenuItem[];
  onAction: (key: string) => void;
}) {
  return (
    <Dropdown
      trigger={["click"]}
      menu={{
        items: items.map((item) => ({ key: item.key, label: item.label, danger: item.danger })),
        onClick: ({ key, domEvent }) => {
          domEvent.stopPropagation();
          onAction(key);
        },
      }}
    >
      <Button
        type="text"
        className={styles.touch}
        aria-label={label}
        icon={<Icon name="ellipsis" />}
        onPointerDown={(event) => event.stopPropagation()}
        onClick={(event) => event.stopPropagation()}
      />
    </Dropdown>
  );
}

export function CatalogCard({
  title,
  meta,
  selected = false,
  showCheckbox = false,
  selectionMode = false,
  onToggle,
  onOpen,
  onHold,
  menu,
}: {
  title: string;
  meta: ReactNode;
  selected?: boolean;
  showCheckbox?: boolean;
  selectionMode?: boolean;
  onToggle?: () => void;
  onOpen?: () => void;
  onHold?: () => void;
  menu?: ReactNode;
}) {
  const [expanded, setExpanded] = useState(false);
  const { consumeClick, ...pointerHandlers } = useOperationHold(onHold);
  const activate = () => {
    if (selectionMode) onToggle?.();
    else onOpen?.();
  };
  const interactive = Boolean(onOpen) || selectionMode;

  return (
    <Card
      className={styles.card}
      style={{ minWidth: 0 }}
      styles={{
        body: { display: "flex", gap: 8, alignItems: "flex-start", minWidth: 0 },
      }}
    >
      {showCheckbox && onToggle ? (
        <span className={styles.touch}>
          <Checkbox
            aria-label={`Выбрать «${title}»`}
            checked={selected}
            onChange={() => onToggle()}
          />
        </span>
      ) : null}
      <div style={{ minWidth: 0, flex: 1, display: "flex", flexDirection: "column", gap: 4 }}>
        <button
          type="button"
          className={
            expanded
              ? `${styles.textButton} ${styles.name}`
              : `${styles.textButton} ${styles.name} ${styles.clamp}`
          }
          aria-expanded={expanded}
          {...pointerHandlers}
          onClick={(event) => {
            event.stopPropagation();
            if (consumeClick()) return;
            setExpanded((value) => !value);
          }}
        >
          {title}
        </button>
        <button
          type="button"
          className={styles.textButton}
          aria-label={
            selectionMode ? `Выбрать «${title}»` : onOpen ? `Открыть группу ${title}` : undefined
          }
          aria-pressed={selectionMode ? selected : undefined}
          {...pointerHandlers}
          onClick={(event) => {
            event.stopPropagation();
            if (consumeClick()) return;
            if (interactive) activate();
          }}
        >
          {meta}
        </button>
      </div>
      {menu}
    </Card>
  );
}

export function CatalogMeta({ children }: { children: ReactNode }) {
  return (
    <Typography.Text type="secondary" style={{ overflowWrap: "anywhere" }}>
      {children}
    </Typography.Text>
  );
}
