import { expect, it } from "vitest";
import { FakeApiClient } from "@/test/FakeApiClient";
import { getTags } from "./tags";

const signal = new AbortController().signal;
const invalidResponse = { name: "ApiError", kind: "unknown", status: null };

it("отклоняет нестроковый тег до извлечения списка", async () => {
  const api = new FakeApiClient(() => ({ items: ["обед", null] }));
  await expect(getTags(api, "ws", undefined, signal)).rejects.toMatchObject(invalidResponse);
});
