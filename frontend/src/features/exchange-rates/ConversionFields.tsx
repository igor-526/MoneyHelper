import { Flex, Input } from "antd";

interface ConversionFieldsProps {
  selectedCode: string;
  quoteCode: string;
  selectedAmount: string;
  quoteAmount: string;
  setSelectedAmount: (amount: string) => void;
  setQuoteAmount: (amount: string) => void;
  hasRate: boolean;
}

export function ConversionFields({
  selectedCode,
  quoteCode,
  selectedAmount,
  quoteAmount,
  setSelectedAmount,
  setQuoteAmount,
  hasRate,
}: ConversionFieldsProps) {
  return (
    <>
      <Flex vertical gap={8} component="label">
        Сумма в {selectedCode}
        <Input
          inputMode="decimal"
          value={selectedAmount}
          onChange={(event) => setSelectedAmount(event.target.value)}
        />
      </Flex>
      <Flex vertical gap={8} component="label">
        Сумма в {quoteCode}
        <Input
          inputMode="decimal"
          disabled={!hasRate}
          value={quoteAmount}
          onChange={(event) => setQuoteAmount(event.target.value)}
        />
      </Flex>
    </>
  );
}
