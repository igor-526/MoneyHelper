import { Flex, Input } from "antd";
import { useConversionAmounts } from "./useConversionAmounts";
import type { ExchangeRate } from "./useExchangeRates";

interface ConversionFieldsProps {
  walletCode: string;
  workspaceCode: string;
  rate: ExchangeRate | null;
}

export function ConversionFields({ walletCode, workspaceCode, rate }: ConversionFieldsProps) {
  const { walletAmount, workspaceAmount, setWalletAmount, setWorkspaceAmount } =
    useConversionAmounts(rate);

  return (
    <>
      <Flex vertical gap={8} component="label">
        Сумма в {walletCode}
        <Input
          inputMode="decimal"
          disabled={rate === null}
          value={rate ? walletAmount : ""}
          onChange={(event) => setWalletAmount(event.target.value)}
        />
      </Flex>
      <Flex vertical gap={8} component="label">
        Сумма в {workspaceCode}
        <Input
          inputMode="decimal"
          disabled={rate === null}
          value={rate ? workspaceAmount : ""}
          onChange={(event) => setWorkspaceAmount(event.target.value)}
        />
      </Flex>
    </>
  );
}
