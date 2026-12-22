import { z } from "zod";
import { dateTimeSchema, idSchema, parseResponse } from "@/lib/apiSchemas";
import type { ApiClient } from "@/types/ApiClient";
import type { User, LoginInput, RegisterInput } from "@/types/api/auth";

const userSchema = z.object({
  id: idSchema,
  email: z.string(),
  created_at: dateTimeSchema,
}) satisfies z.ZodType<User>;

export async function getSession(api: ApiClient, signal: AbortSignal) {
  return parseResponse(userSchema, await api.get("/api/auth/me", { signal }));
}

export async function login(api: ApiClient, input: LoginInput) {
  return parseResponse(userSchema, await api.post("/api/auth/login", input));
}

export async function register(api: ApiClient, input: RegisterInput) {
  return parseResponse(userSchema, await api.post("/api/auth/register", input));
}
