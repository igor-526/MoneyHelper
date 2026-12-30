import { expect, it } from "vitest";
import { FakeApiClient } from "@/test/FakeApiClient";
import {
  getAiExpenseCapability,
  getExpenseJob,
  getExpenseJobResult,
  getExpenseJobs,
  expenseSubmission,
  validateQrReceipt,
} from "./expenseJobs";

const signal = new AbortController().signal;
const invalidResponse = { name: "ApiError", kind: "unknown", status: null };
const job = {
  job_id: "job",
  status: "failed",
  wallet_id: null,
  wallet_amount: null,
  created_at: "2026-01-01T12:00:00Z",
};

function jobApi(fields: Record<string, unknown>) {
  const state = { ...job, ...fields };
  return new FakeApiClient((request) =>
    request.path.endsWith("/jobs") ? { items: [state], total: 1, limit: 20, offset: 0 } : state,
  );
}

it("отклоняет неизвестный статус распознавания", async () => {
  const api = jobApi({ status: "done" });
  await expect(getExpenseJobs(api, "ws", 1, signal)).rejects.toMatchObject(invalidResponse);
});

it.each([
  { error_code: "no_prices", refine_error_code: "no_prices" },
  { error_code: "no_receipt", refine_error_code: null },
  { error_code: "invalid_response", refine_error_code: "invalid_response" },
  { error_code: "provider_error", refine_error_code: "provider_error" },
  { error_code: "future_error", refine_error_code: "future_refine_error" },
  { error_code: "", refine_error_code: "" },
  { error_code: null, refine_error_code: null },
])("сохраняет коды ошибок в списке и состоянии задания %j", async (codes) => {
  const api = jobApi(codes);
  await expect(getExpenseJobs(api, "ws", 1, signal)).resolves.toMatchObject({ items: [codes] });
  await expect(getExpenseJob(api, "ws", "job", signal)).resolves.toMatchObject(codes);
});

it("подставляет null, если поля кодов ошибок отсутствуют", async () => {
  const api = jobApi({});
  const codes = { error_code: null, refine_error_code: null };
  await expect(getExpenseJobs(api, "ws", 1, signal)).resolves.toMatchObject({ items: [codes] });
  await expect(getExpenseJob(api, "ws", "job", signal)).resolves.toMatchObject(codes);
});

it.each([{ error_code: 123 }, { refine_error_code: { code: "timeout" } }])(
  "отклоняет коды ошибок неверного типа в списке и состоянии задания %j",
  async (codes) => {
    const api = jobApi(codes);
    await expect(getExpenseJobs(api, "ws", 1, signal)).rejects.toMatchObject(invalidResponse);
    await expect(getExpenseJob(api, "ws", "job", signal)).rejects.toMatchObject(invalidResponse);
  },
);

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

it("допускает отсутствие новых полей старого backend и отклоняет их неверное значение", async () => {
  const legacy = new FakeApiClient((request) =>
    request.path.endsWith("/capability")
      ? { enabled: true }
      : {
          job_id: "job",
          status: "failed",
          wallet_id: null,
          wallet_amount: null,
          created_at: "2026-01-01T12:00:00Z",
        },
  );
  await expect(getAiExpenseCapability(legacy, "ws", signal)).resolves.toEqual({
    enabled: true,
    qr_enabled: false,
  });
  await expect(getExpenseJob(legacy, "ws", "job", signal)).resolves.toMatchObject({
    job_type: "photo",
  });
  const invalid = new FakeApiClient(async (request) => ({
    ...(await legacy.get<Record<string, unknown>>(request.path)),
    qr_enabled: null,
    job_type: "unknown",
  }));
  await expect(getAiExpenseCapability(invalid, "ws", signal)).rejects.toMatchObject(
    invalidResponse,
  );
  await expect(getExpenseJob(invalid, "ws", "job", signal)).rejects.toMatchObject(invalidResponse);
  expect(legacy.requests.slice(0, 2).every((request) => request.signal === signal)).toBe(true);
});

it.each([
  { receipt_at: "2026-03-01T00:12:00Z" },
  { receipt_total: 120 },
  { receipt_total: "0.00" },
  { fn: 1234567890123456 },
  { currency: "USD" },
  { n: 2 },
])("отклоняет несовместимый ответ валидации QR %j", async (override) => {
  const api = new FakeApiClient(() => ({
    receipt_at: "2026-03-01T00:12:00",
    receipt_total: "120.00",
    currency: "RUB",
    fn: "1234567890123456",
    i: "001",
    fp: "002",
    n: 1,
    ...override,
  }));
  await expect(validateQrReceipt(api, "ws", "test-qr", signal)).rejects.toMatchObject(
    invalidResponse,
  );
});
