import { QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react";
import { createElement, type ReactNode } from "react";
import { describe, expect, it } from "vitest";
import { WorkspaceContext } from "@/features/workspaces/hooks/WorkspaceContext";
import { ApiClientProvider } from "@/api";
import { createQueryClient } from "@/app/createQueryClient";
import { type FakeHandler, FakeApiClient } from "@/test/FakeApiClient";
import { createToastSpy } from "@/test/toastSpy";
import { tagsQueryKey, useTags } from "./useTags";

const TEST_WORKSPACE_ID = "workspace-1";

function setup(handler: FakeHandler) {
  const api = new FakeApiClient(handler);
  const client = createQueryClient(createToastSpy());
  const wrapper = ({ children }: { children: ReactNode }) =>
    createElement(
      QueryClientProvider,
      { client },
      createElement(ApiClientProvider, {
        client: api,
        children: createElement(WorkspaceContext.Provider, { value: TEST_WORKSPACE_ID, children }),
      }),
    );
  return { api, wrapper };
}

describe("useTags", () => {
  it("без type запрашивает общие теги воркспейса", async () => {
    const { api, wrapper } = setup(() => ({ items: ["зарплата", "кафе", "поездка"] }));

    const { result } = renderHook(() => useTags(), { wrapper });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data).toEqual(["зарплата", "кафе", "поездка"]);
    expect(api.requests[0]).toMatchObject({
      method: "GET",
      path: `/api/workspaces/${TEST_WORKSPACE_ID}/tags`,
      query: undefined,
    });
  });

  it("с type=expense и type=income передаёт query.type и кэширует раздельно", async () => {
    const { api, wrapper } = setup((request) => ({
      items: request.query?.type === "expense" ? ["кафе"] : ["зарплата"],
    }));

    const expense = renderHook(() => useTags("expense"), { wrapper });
    await waitFor(() => expect(expense.result.current.isSuccess).toBe(true));
    expect(expense.result.current.data).toEqual(["кафе"]);

    const income = renderHook(() => useTags("income"), { wrapper });
    await waitFor(() => expect(income.result.current.isSuccess).toBe(true));
    expect(income.result.current.data).toEqual(["зарплата"]);

    expect(api.requests).toHaveLength(2);
    expect(api.requests[0]?.query).toEqual({ type: "expense" });
    expect(api.requests[1]?.query).toEqual({ type: "income" });
  });

  it("не делает запрос при enabled=false", () => {
    const { api, wrapper } = setup(() => ({ items: [] }));
    renderHook(() => useTags("expense", false), { wrapper });
    expect(api.requests).toEqual([]);
  });

  it("tagsQueryKey возвращает префикс без type и ключ с type", () => {
    expect(tagsQueryKey(TEST_WORKSPACE_ID)).toEqual(["tags", TEST_WORKSPACE_ID]);
    expect(tagsQueryKey(TEST_WORKSPACE_ID, "expense")).toEqual([
      "tags",
      TEST_WORKSPACE_ID,
      "expense",
    ]);
  });
});
