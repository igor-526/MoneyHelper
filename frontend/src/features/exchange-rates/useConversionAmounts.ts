import { useState } from "react";
import { convertAmount } from "./convertAmount";
import type { ExchangeRate } from "./useExchangeRates";

const DIRECTIONS = {
  wallet: ["wallet_amount", "workspace_amount"],
  workspace: ["workspace_amount", "wallet_amount"],
} as const;

export function useConversionAmounts(rate: ExchangeRate | null) {
  const [input, setInput] = useState<{ source: keyof typeof DIRECTIONS; amount: string }>({
    source: "wallet",
    amount: "1",
  });
  const [source, target] = DIRECTIONS[input.source];
  const result = rate ? convertAmount(input.amount, rate[source], rate[target]) : "";
  return {
    walletAmount: input.source === "wallet" ? input.amount : result,
    workspaceAmount: input.source === "workspace" ? input.amount : result,
    setWalletAmount: (amount: string) => setInput({ source: "wallet", amount }),
    setWorkspaceAmount: (amount: string) => setInput({ source: "workspace", amount }),
  };
}
