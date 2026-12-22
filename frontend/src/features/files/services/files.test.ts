import { expect, it } from "vitest";
import { FakeApiClient } from "@/test/FakeApiClient";
import { uploadFile } from "./files";

const invalidResponse = { name: "ApiError", kind: "unknown", status: null };

it("отклоняет дробный размер загруженного файла", async () => {
  const api = new FakeApiClient(() => ({
    id: "file",
    filename: "a.txt",
    content_type: "text/plain",
    size_bytes: 0.5,
    url: "/a.txt",
    is_image: false,
  }));
  await expect(uploadFile(api, "ws", new File(["a"], "a.txt"))).rejects.toMatchObject(
    invalidResponse,
  );
});
