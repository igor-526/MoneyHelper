import { CurrencyPicker as Picker, type CurrencyPickerProps } from "@/ui/CurrencyPicker";
import { useCurrencies } from "@/features/currencies/hooks/useCurrencies";

export function CurrencyPicker(props: CurrencyPickerProps) {
  const { data, isPending, isError } = useCurrencies();
  return <Picker {...props} currencies={data} isPending={isPending} isError={isError} />;
}
