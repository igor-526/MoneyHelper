import { z } from "zod";
import {
  dateTimeSchema,
  emptySchema,
  idSchema,
  pageSchema,
  parseResponse,
  rateSchema,
} from "@/lib/apiSchemas";
import type { ApiClient } from "@/types/ApiClient";
import type { Wallet, AttachWalletValues, WalletFormValues, WalletRate } from "@/types/api/wallets";

const walletSchema = z.object({
  id: idSchema,
  name: z.string(),
  currency_id: idSchema,
  icon: z.string(),
  workspace_count: z.int().positive(),
  auto_topup_category_id: idSchema.nullable().default(null),
  created_at: dateTimeSchema,
  updated_at: dateTimeSchema.nullable(),
}) satisfies z.ZodType<Wallet>;

const walletPageSchema = pageSchema(walletSchema);

const walletRateSchema = z.object({
  workspace_currency_id: idSchema,
  wallet_currency_id: idSchema,
  rate: rateSchema.nullable(),
}) satisfies z.ZodType<WalletRate>;

export async function attachWallet(
  api: ApiClient,
  workspaceId: string,
  values: AttachWalletValues,
) {
  return parseResponse(
    walletSchema,
    await api.post(`/api/workspaces/${workspaceId}/wallets/attach`, values),
  );
}

export async function getAvailableWallets(
  api: ApiClient,
  workspaceId: string,
  signal: AbortSignal,
) {
  const wallets: Wallet[] = [];
  let total: number;
  do {
    const page = parseResponse(
      walletPageSchema,
      await api.get(`/api/workspaces/${workspaceId}/wallets/available`, {
        query: { limit: 100, offset: wallets.length },
        signal,
      }),
    );
    if (!page.items.length) break;
    wallets.push(...page.items);
    total = page.total;
  } while (wallets.length < total);
  return wallets;
}

export async function createWallet(api: ApiClient, workspaceId: string, values: WalletFormValues) {
  return parseResponse(
    walletSchema,
    await api.post(`/api/workspaces/${workspaceId}/wallets`, values),
  );
}

export async function deleteWallet(
  api: ApiClient,
  workspaceId: string,
  { id, confirmDelete }: { id: string; confirmDelete: boolean },
) {
  return parseResponse(
    emptySchema,
    await api.delete(`/api/workspaces/${workspaceId}/wallets/${id}`, {
      query: { confirm_delete: confirmDelete || undefined },
    }),
  );
}

export async function updateWallet(
  api: ApiClient,
  workspaceId: string,
  { id, values }: { id: string; values: WalletFormValues },
) {
  return parseResponse(
    walletSchema,
    await api.put(`/api/workspaces/${workspaceId}/wallets/${id}`, values),
  );
}

export async function getWalletRates(
  api: ApiClient,
  workspaceId: string,
  walletId: string,
  signal: AbortSignal,
) {
  return parseResponse(
    walletRateSchema,
    await api.get(`/api/workspaces/${workspaceId}/wallets/${walletId}/rates`, {
      signal,
    }),
  );
}

export async function getWorkspaceHasWallets(
  api: ApiClient,
  workspaceId: string | undefined,
  signal: AbortSignal,
) {
  const page = parseResponse(
    walletPageSchema,
    await api.get(`/api/workspaces/${workspaceId}/wallets`, {
      query: { limit: 1, offset: 0 },
      signal,
    }),
  );
  return page.total > 0;
}

export async function getWallets(api: ApiClient, workspaceId: string, signal: AbortSignal) {
  const wallets: Wallet[] = [];
  const limit = 100;
  let total: number;
  do {
    const page = parseResponse(
      walletPageSchema,
      await api.get(`/api/workspaces/${workspaceId}/wallets`, {
        query: { limit, offset: wallets.length },
        signal,
      }),
    );
    if (page.items.length === 0) break;
    wallets.push(...page.items);
    total = page.total;
  } while (wallets.length < total);
  return wallets;
}
