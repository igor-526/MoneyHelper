import { expect, it } from "vitest";
import { FakeApiClient } from "@/test/FakeApiClient";
import { createCategory, deleteCategory } from "./categories";

const error = { kind: "unknown", status: null };

it("отклоняет созданную категорию без поля parent_id", async () => {
  const values = { type: "income" as const, name: "Доход", icon: "wallet" };
  const api = new FakeApiClient(() => ({
    ...values,
    id: "cat",
    created_at: "2026-01-01T00:00:00Z",
    updated_at: null,
  }));
  await expect(createCategory(api, "ws", values)).rejects.toMatchObject(error);
});

it("отклоняет тело ответа при удалении категории", async () => {
  await expect(deleteCategory(new FakeApiClient(() => ({})), "ws", "cat")).rejects.toMatchObject(
    error,
  );
});
