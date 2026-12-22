import { emptySchema, parseResponse } from "@/lib/apiSchemas";
import type { ApiClient } from "@/types/ApiClient";
import type { ChangePasswordInput } from "@/types/api/settings";

export async function changePassword(api: ApiClient, input: ChangePasswordInput) {
  return parseResponse(emptySchema, await api.post("/api/auth/password", input));
}

export async function logout(api: ApiClient) {
  return parseResponse(emptySchema, await api.post("/api/auth/logout"));
}
