import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { type ReactNode, useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { WorkspaceContext } from "@/features/workspaces/hooks/WorkspaceContext";
import { ApiClientProvider, ApiError } from "@/api";
import { createQueryClient } from "@/app/createQueryClient";
import { ToastProvider } from "@/app/ToastProvider";
import { FakeApiClient, type FakeHandler } from "@/test/FakeApiClient";
import { createToastSpy } from "@/test/toastSpy";
import { type FileAttachment } from "@/types/api/files";
import { formatFileSize } from "@/lib/fileSize";
import { FileAttachmentsField } from "./FileAttachmentsField";

const WORKSPACE_ID = "ws-1";

const PHOTO: FileAttachment = {
  id: "f-photo",
  filename: "receipt.jpg",
  content_type: "image/jpeg",
  size_bytes: 2048,
  url: "https://cdn.test/receipt.jpg",
  is_image: true,
};

const PDF: FileAttachment = {
  id: "f-pdf",
  filename: "invoice.pdf",
  content_type: "application/pdf",
  size_bytes: 1_572_864,
  url: "https://cdn.test/invoice.pdf",
  is_image: false,
};

function setup(handler: FakeHandler) {
  const api = new FakeApiClient(handler);
  const client = createQueryClient(createToastSpy());
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>
      <ApiClientProvider client={api}>
        <WorkspaceContext.Provider value={WORKSPACE_ID}>
          <ToastProvider>{children}</ToastProvider>
        </WorkspaceContext.Provider>
      </ApiClientProvider>
    </QueryClientProvider>
  );
  return { api, wrapper };
}

function ControlledField({
  initial = [],
  onUploadingChange,
  disabled,
}: {
  initial?: FileAttachment[];
  onUploadingChange?: (isUploading: boolean) => void;
  disabled?: boolean;
}) {
  const [files, setFiles] = useState<FileAttachment[]>(initial);
  return (
    <FileAttachmentsField
      files={files}
      onChange={setFiles}
      onUploadingChange={onUploadingChange}
      disabled={disabled}
    />
  );
}

describe("formatFileSize", () => {
  it("форматирует байты, килобайты и мегабайты", () => {
    expect(formatFileSize(512)).toBe("512 Б");
    expect(formatFileSize(1536)).toBe("1.5 КБ");
    expect(formatFileSize(1_572_864)).toBe("1.5 МБ");
  });
});

describe("FileAttachmentsField", () => {
  it("немедленно загружает фото и документ, показывает индикатор загрузки и превью/ссылку", async () => {
    let resolvePhoto: (value: FileAttachment) => void = () => {};
    let resolvePdf: (value: FileAttachment) => void = () => {};
    let calls = 0;
    const { api, wrapper } = setup(() => {
      calls += 1;
      if (calls === 1) {
        return new Promise<FileAttachment>((resolve) => {
          resolvePhoto = resolve;
        });
      }
      return new Promise<FileAttachment>((resolve) => {
        resolvePdf = resolve;
      });
    });
    const onUploadingChange = vi.fn();

    render(<ControlledField onUploadingChange={onUploadingChange} />, { wrapper });

    const input = screen.getByLabelText("Прикрепить файл");
    expect(input).toHaveStyle({ display: "none" });
    await userEvent.upload(input, [
      new File(["img"], "receipt.jpg", { type: "image/jpeg" }),
      new File(["pdf"], "invoice.pdf", { type: "application/pdf" }),
    ]);

    expect(await screen.findByText("receipt.jpg")).toBeInTheDocument();
    expect(screen.getByText("invoice.pdf")).toBeInTheDocument();
    expect(onUploadingChange).toHaveBeenLastCalledWith(true);

    const uploadRequests = api.requests.filter(
      (request) =>
        request.method === "POST" && request.path === `/api/workspaces/${WORKSPACE_ID}/files`,
    );
    expect(uploadRequests).toHaveLength(2);
    expect(uploadRequests[0]?.body).toBeInstanceOf(FormData);

    resolvePhoto(PHOTO);
    resolvePdf(PDF);

    await waitFor(() => expect(onUploadingChange).toHaveBeenLastCalledWith(false));

    const img = await screen.findByRole("img", { name: "receipt.jpg" });
    expect(img).toHaveAttribute("src", PHOTO.url);

    const link = screen.getByRole("link", { name: "Открыть файл invoice.pdf" });
    expect(link).toHaveAttribute("href", PDF.url);
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
    expect(screen.getByText("1.5 МБ")).toBeInTheDocument();
  });

  it("открепляет файл локально без вызова DELETE в API", async () => {
    const { api, wrapper } = setup(() => ({}));
    render(<ControlledField initial={[PHOTO, PDF]} />, { wrapper });

    await userEvent.click(screen.getByRole("button", { name: "Открепить файл invoice.pdf" }));

    expect(screen.queryByText("invoice.pdf")).not.toBeInTheDocument();
    expect(screen.getByText("receipt.jpg")).toBeInTheDocument();
    expect(api.requests.filter((r) => r.method === "DELETE")).toHaveLength(0);
  });

  it("отклоняет пустой и слишком большой файл до обращения к API", async () => {
    const { api, wrapper } = setup(() => PHOTO);
    render(<ControlledField />, { wrapper });

    const input = screen.getByLabelText("Прикрепить файл");
    const empty = new File([], "empty.txt", { type: "text/plain" });
    const huge = new File(["x"], "huge.pdf", { type: "application/pdf" });
    Object.defineProperty(huge, "size", { value: 11_000_000 });

    await userEvent.upload(input, [empty, huge]);

    expect(await screen.findByText("Файл «empty.txt» пустой")).toBeInTheDocument();
    expect(
      await screen.findByText("Файл «huge.pdf» превышает допустимый размер 10 МБ"),
    ).toBeInTheDocument();
    expect(api.requests).toHaveLength(0);
  });

  it("показывает ошибку API и снимает флаг загрузки при отказе сервера", async () => {
    const { wrapper } = setup(() => {
      throw new ApiError({
        kind: "server",
        status: 503,
        detail: "Хранилище файлов не настроено",
      });
    });
    const onUploadingChange = vi.fn();

    render(<ControlledField onUploadingChange={onUploadingChange} />, { wrapper });

    await userEvent.upload(
      screen.getByLabelText("Прикрепить файл"),
      new File(["data"], "doc.pdf", { type: "application/pdf" }),
    );

    expect(await screen.findByText("Хранилище файлов не настроено")).toBeInTheDocument();
    await waitFor(() => expect(onUploadingChange).toHaveBeenLastCalledWith(false));
  });
});
