import { expect, it } from "vitest";
import { FakeApiClient } from "@/test/FakeApiClient";
import { getExpenseJobResult, getExpenseJobs, expenseSubmission } from "./expenseJobs";

const signal = new AbortController().signal;
const invalidResponse = { name: "ApiError", kind: "unknown", status: null };

it("отклоняет неизвестный статус распознавания", async () => {
  const api = new FakeApiClient(() => ({
    items: [
      {
        job_id: "job",
        status: "done",
        wallet_id: null,
        wallet_amount: null,
        created_at: "2026-01-01T12:00:00Z",
      },
    ],
    total: 1,
    limit: 20,
    offset: 0,
  }));
  await expect(getExpenseJobs(api, "ws", 1, signal)).rejects.toMatchObject(invalidResponse);
});

it("отклоняет пустой идентификатор подтверждённого расхода", async () => {
  const api = new FakeApiClient(() => ({ ids: [""] }));
  await expect(
    expenseSubmission(api, "ws", "job", { key: "key", blocks: [] }),
  ).rejects.toMatchObject(invalidResponse);
});

const preview = {
  wallet_id: "wallet",
  wallet_amount: null,
  currency: "USD",
  warnings: [],
  blocks: [
    {
      id: "block",
      occurred_at: null,
      currency: "VND",
      receipt_total: "5",
      needs_wallet_amount: true,
      items: [{ category_id: "category", amount: "5", comment: null }],
    },
  ],
};

it("открывает старый результат распознавания без списка позиций", async () => {
  const api = new FakeApiClient(() => preview);
  await expect(getExpenseJobResult(api, "ws", "job", signal)).resolves.toMatchObject({
    blocks: [{ items: [{ positions: [] }] }],
  });
});

it("отклоняет позиции распознавания с денежными значениями в числах", async () => {
  const api = new FakeApiClient(() => ({
    ...preview,
    blocks: preview.blocks.map((block) => ({
      ...block,
      items: block.items.map((item) => ({
        ...item,
        positions: [
          {
            name: "Чай",
            quantity: null,
            unit: null,
            quantity_hint: "2 × 3",
            amount: null,
            source_amount: 5,
          },
        ],
      })),
    })),
  }));
  await expect(getExpenseJobResult(api, "ws", "job", signal)).rejects.toMatchObject(
    invalidResponse,
  );
});
