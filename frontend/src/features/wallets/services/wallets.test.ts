import { expect, it } from "vitest";
import { FakeApiClient } from "@/test/FakeApiClient";
import { attachWallet, getWalletRates, deleteWallet, getWorkspaceHasWallets } from "./wallets";

const error = { kind: "unknown", status: null };

it("отклоняет подключённый кошелёк без числа воркспейсов", async () => {
  const api = new FakeApiClient(() => ({
    id: "wallet",
    name: "Карта",
    icon: "wallet",
    currency_id: "cur",
    auto_topup_category_id: null,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: null,
  }));
  await expect(attachWallet(api, "ws", { wallet_id: "wallet" })).rejects.toMatchObject(error);
});

it("отклоняет числовой курс вместо строки", async () => {
  const api = new FakeApiClient(() => ({
    workspace_currency_id: "cur1",
    wallet_currency_id: "cur2",
    rate: 1.5,
  }));
  await expect(
    getWalletRates(api, "ws", "wallet", new AbortController().signal),
  ).rejects.toMatchObject(error);
});

it("отклоняет тело ответа при удалении кошелька", async () => {
  await expect(
    deleteWallet(new FakeApiClient(() => ({})), "ws", { id: "wallet", confirmDelete: true }),
  ).rejects.toMatchObject(error);
});

it("проверяет элементы страницы даже при запросе количества кошельков", async () => {
  const api = new FakeApiClient(() => ({ items: [{}], total: 1, limit: 1, offset: 0 }));
  await expect(
    getWorkspaceHasWallets(api, "ws", new AbortController().signal),
  ).rejects.toMatchObject(error);
});
