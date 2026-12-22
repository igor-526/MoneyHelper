import { multiplyAmounts } from "./convertAmount";
import type { CurrencySources, ExchangeCurrency } from "@/types/api/exchange-rates";

export interface ConversionRatio {
  selected: string;
  quote: string;
}

interface ConversionSource {
  id: string;
  walletId: string;
  walletName: string;
  name: string;
  ratio: ConversionRatio | null;
  usesFixedRate?: boolean;
}

interface ConversionGroup {
  currency: ExchangeCurrency;
  sources: ConversionSource[];
}

export function conversionSources(currencies: CurrencySources[]): ConversionGroup[] {
  const groups = new Map<string, ConversionGroup>(
    currencies.map(({ currency, wallets }) => [
      currency.id,
      {
        currency,
        sources: wallets.map(({ id, name, rate }) => ({
          id: `wallet:${id}`,
          walletId: id,
          walletName: name,
          name,
          ratio: rate ? { selected: rate.wallet_amount, quote: rate.workspace_amount } : null,
        })),
      },
    ]),
  );

  for (const { currency, wallets } of currencies) {
    for (const { id, name, rate: topup, fixed_rates: fixedRates } of wallets) {
      for (const { target_currency: target, rate } of fixedRates ?? []) {
        const targetGroup = groups.get(target.id) ?? { currency: target, sources: [] };
        const amount = topup && multiplyAmounts(topup.wallet_amount, rate);
        targetGroup.sources.push({
          id: `fixed:${id}:${target.id}`,
          walletId: id,
          walletName: name,
          name: `${name} · ${currency.code}`,
          ratio: topup && amount ? { selected: amount, quote: topup.workspace_amount } : null,
          usesFixedRate: true,
        });
        groups.set(target.id, targetGroup);
      }
    }
  }

  return [...groups.values()];
}
