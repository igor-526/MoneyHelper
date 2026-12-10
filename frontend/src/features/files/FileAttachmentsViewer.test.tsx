import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { DESKTOP_QUERY } from "@/shared/ui/useIsMobile";
import { setMedia } from "@/test/matchMedia";
import type { FileAttachment } from "./FileAttachment";
import { FileAttachmentsViewer } from "./FileAttachmentsViewer";

const FILES: FileAttachment[] = [
  {
    id: "f1",
    filename: "receipt.png",
    content_type: "image/png",
    size_bytes: 5120,
    url: "https://cdn.test/receipt.png",
    is_image: true,
  },
  {
    id: "f2",
    filename: "statement.pdf",
    content_type: "application/pdf",
    size_bytes: 204_800,
    url: "https://cdn.test/statement.pdf",
    is_image: false,
  },
];

describe("FileAttachmentsViewer", () => {
  it("на телефоне открывается в Drawer и отображает фото и ссылку документа", () => {
    render(<FileAttachmentsViewer open onClose={vi.fn()} files={FILES} />);

    expect(document.querySelector(".ant-drawer")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "receipt.png" })).toHaveAttribute("src", FILES[0]?.url);
    const link = screen.getByRole("link", { name: "Открыть файл statement.pdf" });
    expect(link).toHaveAttribute("href", FILES[1]?.url);
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
    expect(screen.getByText("200 КБ")).toBeInTheDocument();
  });

  it("на широком экране открывается в Modal", () => {
    setMedia(DESKTOP_QUERY, true);
    render(<FileAttachmentsViewer open onClose={vi.fn()} files={FILES} />);

    expect(document.querySelector(".ant-modal")).toBeInTheDocument();
    expect(document.querySelector(".ant-drawer")).not.toBeInTheDocument();
  });
});
