import { expect, it } from "vitest";
import { FakeApiClient } from "@/test/FakeApiClient";
import { getExpenseJobs, expenseSubmission } from "./expenseJobs";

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
