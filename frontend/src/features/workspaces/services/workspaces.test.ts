import { expect, it } from "vitest";
import { FakeApiClient } from "@/test/FakeApiClient";
import { deleteWorkspace, getWorkspaces } from "./workspaces";

const error = { kind: "unknown", status: null };

it("отклоняет страницу с воркспейсом без основной валюты", async () => {
  const api = new FakeApiClient(() => ({
    items: [{ id: "ws", name: "Личное", created_at: "2026-01-01T00:00:00Z", updated_at: null }],
    total: 1,
    limit: 100,
    offset: 0,
  }));
  await expect(getWorkspaces(api, new AbortController().signal)).rejects.toMatchObject(error);
});

it("отклоняет тело ответа при удалении воркспейса", async () => {
  await expect(deleteWorkspace(new FakeApiClient(() => ({})), "ws")).rejects.toMatchObject(error);
});
