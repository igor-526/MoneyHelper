import { Button, Dropdown, type MenuProps, Space } from "antd";
import { Icon } from "@/ui/Icon";

export interface SplitIconButtonProps {
  label: string;
  icon?: string;
  onClick: () => void;
  disabled?: boolean;
  menuLabel?: string;
  menuItems?: MenuProps["items"];
  onMenuClick?: MenuProps["onClick"];
}

/** Сдвоенная кнопка-иконка: акцентное основное действие слева и неакцентное меню справа. */
export function SplitIconButton({
  label,
  icon = "plus",
  onClick,
  disabled,
  menuLabel = "Дополнительные действия",
  menuItems,
  onMenuClick,
}: SplitIconButtonProps) {
  const primaryButton = (
    <Button
      type="primary"
      icon={<Icon name={icon} />}
      aria-label={label}
      title={label}
      disabled={disabled}
      onClick={onClick}
    />
  );

  if (!menuItems || menuItems.length === 0) {
    return primaryButton;
  }

  return (
    <Space.Compact>
      {primaryButton}
      <Dropdown trigger={["click"]} menu={{ items: menuItems, onClick: onMenuClick }}>
        <Button
          type="default"
          icon={<Icon name="ellipsis" />}
          aria-label={menuLabel}
          title={menuLabel}
          aria-haspopup="menu"
          disabled={disabled}
        />
      </Dropdown>
    </Space.Compact>
  );
}
