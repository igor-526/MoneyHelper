import { useState } from "react";
import type { ConversionRatio } from "@/lib/exchange-rates/conversionSources";
import { convertAmount } from "@/lib/exchange-rates/convertAmount";

const DIRECTIONS = {
  selected: ["selected", "quote"],
  quote: ["quote", "selected"],
} as const;

export function useConversionAmounts(ratio: ConversionRatio | null) {
  const [input, setInput] = useState<{ source: keyof typeof DIRECTIONS; amount: string }>({
    source: "selected",
    amount: "1",
  });
  const [source, target] = DIRECTIONS[input.source];
  const result = ratio ? convertAmount(input.amount, ratio[source], ratio[target]) : "";
  return {
    selectedAmount: input.source === "selected" ? input.amount : result,
    quoteAmount: input.source === "quote" ? input.amount : result,
    resetAmounts: () => setInput({ source: "selected", amount: "1" }),
    setSelectedAmount: (amount: string) => setInput({ source: "selected", amount }),
    setQuoteAmount: (amount: string) => setInput({ source: "quote", amount }),
  };
}
