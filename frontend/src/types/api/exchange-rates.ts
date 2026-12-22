export interface ExchangeRatePoint {
  date: string;
  rate: string;
}

export interface ExchangeRateHistory {
  base_currency_id: string;
  quote_currency_id: string;
  points: ExchangeRatePoint[];
  wallet_points: Record<string, ExchangeRatePoint[]>;
}

export interface ExchangeCurrency {
  id: string;
  code: string;
}

export interface ExchangeRate {
  workspace_amount: string;
  wallet_amount: string;
}

export interface ExchangeSource {
  id: string;
  name: string;
  rate: ExchangeRate | null;
  fixed_rates?: { target_currency: ExchangeCurrency; rate: string }[];
}

export interface CurrencySources {
  currency: ExchangeCurrency;
  wallets: ExchangeSource[];
}

export interface ExchangeRates {
  workspace_currency: ExchangeCurrency;
  currencies: CurrencySources[];
}
