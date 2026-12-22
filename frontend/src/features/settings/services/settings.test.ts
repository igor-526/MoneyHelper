import { expect, it } from "vitest";
import { FakeApiClient } from "@/test/FakeApiClient";
import { changePassword, logout } from "./settings";

const error = { kind: "unknown", status: null };

it("отклоняет непустые ответы при смене пароля и выходе", async () => {
  const api = new FakeApiClient(() => null);
  await expect(
    changePassword(api, { current_password: "старый пароль", new_password: "новый пароль" }),
  ).rejects.toMatchObject(error);
  await expect(logout(api)).rejects.toMatchObject(error);
});
