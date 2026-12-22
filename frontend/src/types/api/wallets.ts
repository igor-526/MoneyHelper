/** Форма ответа backend (`WalletOut`) — без camelCase-маппинга (design.md, раздел «Wallet»). */
export interface Wallet {
  id: string;
  name: string;
  icon: string;
  currency_id: string;
  workspace_count?: number;
  auto_topup_category_id?: string | null;
  created_at: string;
  updated_at: string | null;
}

/** Форма тела запроса `WalletCreate`/`WalletUpdate`; совпадает с именами полей формы. */
export interface WalletFormValues {
  name: string;
  icon: string;
  currency_id: string;
  auto_topup_category_id?: string | null;
}

export interface AttachWalletValues {
  wallet_id: string;
  auto_topup_category_id?: string | null;
}

/** Форма ответа backend (`WalletRateOut`, 029): `rate` — `null`, если пополнений с обеими ногами ещё нет. */
export interface WalletRate {
  workspace_currency_id: string;
  wallet_currency_id: string;
  rate: string | null;
}
