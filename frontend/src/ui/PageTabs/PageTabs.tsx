import { Segmented } from "antd";
import { useId } from "react";
import styles from "./PageTabs.module.css";

export interface PageTabOption<T extends string = string> {
  value: T;
  label: string;
}

export interface PageTabsProps<T extends string = string> {
  options: readonly PageTabOption<T>[];
  value: T;
  onChange: (value: T) => void;
  ariaLabel: string;
}

/** Единый переключатель вкладок на страницах приложения. */
export function PageTabs<T extends string = string>({
  options,
  value,
  onChange,
  ariaLabel,
}: PageTabsProps<T>) {
  const name = useId();

  return (
    <Segmented<T>
      className={styles.tabs}
      aria-label={ariaLabel}
      name={name}
      block
      value={value}
      onChange={onChange}
      options={options.map((option) => ({
        value: option.value,
        label: option.label,
        title: option.label,
      }))}
    />
  );
}
