import { Segmented } from "antd";
import styles from "./ThemeSwitch.module.css";
import { useThemeMode } from "@/hooks/useThemeMode";
import type { ThemeMode } from "@/types/theme";
import { Icon } from "@/ui/Icon";

const OPTIONS: { value: ThemeMode; label: string; icon: string }[] = [
  { value: "system", label: "Авто", icon: "smartphone" },
  { value: "light", label: "Светлая", icon: "sun" },
  { value: "dark", label: "Тёмная", icon: "moon" },
];

export function ThemeSwitch() {
  const { mode, setMode } = useThemeMode();
  return (
    <Segmented<ThemeMode>
      aria-label="Тема оформления"
      block
      value={mode}
      onChange={setMode}
      options={OPTIONS.map(({ value, label, icon }) => ({
        value,
        title: label,
        label: (
          <span className={styles.option}>
            <Icon name={icon} size={18} />
            <span className={styles.label}>{label}</span>
          </span>
        ),
      }))}
    />
  );
}
