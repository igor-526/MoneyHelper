import { expect, it } from "vitest";
import { FakeApiClient } from "@/test/FakeApiClient";
import { getSession } from "./auth";

const error = { kind: "unknown", status: null };

it("отклоняет сессию без даты создания", async () => {
  const api = new FakeApiClient(() => ({ id: "user", email: "user@example.com" }));
  await expect(getSession(api, new AbortController().signal)).rejects.toMatchObject(error);
});
