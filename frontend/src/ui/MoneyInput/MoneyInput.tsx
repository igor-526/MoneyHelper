import { Input } from "antd";
import type { ChangeEvent } from "react";
import { formatAmount, isValidMoneyAmount, normalizeMoneyAmount } from "@/lib/moneyInput";

export interface MoneyInputProps {
  value: string;
  onChange: (value: string) => void;
  decimalPlaces?: number;
  placeholder?: string;
  disabled?: boolean;
  id?: string;
  suffix?: string;
  status?: "error";
  "aria-label"?: string;
}

/**
 * Контролируемый ввод денежной суммы: значение всегда строка, никогда не приводится к `number`.
 * `onChange(value: string)` совместим с `Form.Item` без дополнительных пропов (`getValueFromEvent` по умолчанию).
 */
export function MoneyInput({
  value,
  onChange,
  decimalPlaces,
  placeholder,
  disabled,
  id,
  suffix,
  status,
  "aria-label": ariaLabel,
}: MoneyInputProps) {
  const handleChange = (event: ChangeEvent<HTMLInputElement>) => {
    const next = event.target.value;
    if (isValidMoneyAmount(next, decimalPlaces)) {
      onChange(normalizeMoneyAmount(next) ?? next);
    }
  };

  return (
    <Input
      id={id}
      suffix={suffix}
      status={status}
      aria-invalid={status === "error" || undefined}
      aria-label={ariaLabel}
      value={decimalPlaces === 0 ? formatAmount(value ?? "", 0) : value}
      onChange={handleChange}
      inputMode="decimal"
      autoComplete="off"
      placeholder={placeholder}
      disabled={disabled}
    />
  );
}
