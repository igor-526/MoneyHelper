export interface FixedRateValues {
  wallet_id: string;
  target_currency_id: string;
  rate: string;
  occurred_at: string;
}

export interface FixedRate extends FixedRateValues {
  id: string;
}
