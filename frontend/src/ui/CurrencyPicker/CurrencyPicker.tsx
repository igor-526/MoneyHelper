import { Select } from "antd";
import type { Currency } from "@/types/api/currencies";

interface CurrencyPickerBaseProps {
  /** Подставляется `Form.Item`, чтобы подпись поля связывалась с выбором. */
  id?: string;
  placeholder?: string;
  disabled?: boolean;
  /** Ограничивает список опций переданными id валют. При отсутствии — список полный (текущее поведение). */
  allowedIds?: string[];
  /** Кнопка очистки одиночного выбора; по умолчанию включена. */
  allowClear?: boolean;
}

interface SingleCurrencyPickerProps extends CurrencyPickerBaseProps {
  multiple?: false;
  value: string | undefined;
  onChange: (value: string | undefined) => void;
}

interface MultipleCurrencyPickerProps extends CurrencyPickerBaseProps {
  multiple: true;
  value: string[];
  onChange: (value: string[]) => void;
}

export type CurrencyPickerProps = SingleCurrencyPickerProps | MultipleCurrencyPickerProps;

const UNAVAILABLE_PLACEHOLDER = "Валюты недоступны";

/** Выбор одной или нескольких валют из переданного справочника; данные подставляет `features/currencies`. */
export function CurrencyPicker(
  props: CurrencyPickerProps & {
    currencies: Currency[] | undefined;
    isPending: boolean;
    isError: boolean;
  },
) {
  const { currencies, isPending, isError } = props;

  const visibleCurrencies = (currencies ?? []).filter(
    (currency) => props.allowedIds === undefined || props.allowedIds.includes(currency.id),
  );
  const options = visibleCurrencies.map((currency) => ({
    value: currency.id,
    label: `${currency.code} — ${currency.name}`,
  }));
  const placeholder = isError ? UNAVAILABLE_PLACEHOLDER : props.placeholder;

  if (props.multiple) {
    return (
      <Select
        id={props.id}
        mode="multiple"
        value={props.value}
        onChange={props.onChange}
        options={options}
        loading={isPending}
        disabled={props.disabled || isError}
        placeholder={placeholder}
      />
    );
  }

  return (
    <Select
      id={props.id}
      value={props.value}
      onChange={props.onChange}
      options={options}
      loading={isPending}
      disabled={props.disabled || isError}
      placeholder={placeholder}
      allowClear={props.allowClear ?? true}
    />
  );
}
