import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { PageTabs } from "./PageTabs";

const OPTIONS = [
  { value: "first", label: "Первая" },
  { value: "second", label: "Вторая" },
  { value: "third", label: "Третья" },
] as const;

describe("PageTabs", () => {
  it("отрисовывает все опции и пробрасывает aria-label", () => {
    render(<PageTabs options={OPTIONS} value="first" onChange={vi.fn()} ariaLabel="Раздел" />);

    expect(screen.getByRole("radiogroup", { name: "Раздел" })).toBeInTheDocument();
    const radios = screen.getAllByRole("radio");
    expect(radios).toHaveLength(3);
    expect(screen.getByRole("radio", { name: "Первая" })).toBeChecked();
    expect(screen.getByRole("radio", { name: "Вторая" })).not.toBeChecked();
    expect(screen.getByRole("radio", { name: "Третья" })).not.toBeChecked();
  });

  it("переключает активную вкладку по клику", async () => {
    const onChange = vi.fn();
    render(<PageTabs options={OPTIONS} value="first" onChange={onChange} ariaLabel="Раздел" />);

    // Радио-инпут `Segmented` скрыт (`pointer-events: none`), клик идёт по видимой подписи.
    await userEvent.click(screen.getByText("Вторая"));

    expect(onChange).toHaveBeenCalledWith("second");
  });

  it("поддерживает переключение вкладок с клавиатуры", async () => {
    const onChange = vi.fn();
    render(<PageTabs options={OPTIONS} value="first" onChange={onChange} ariaLabel="Раздел" />);

    const second = screen.getByRole("radio", { name: "Вторая" });
    second.focus();
    await userEvent.keyboard(" ");

    expect(onChange).toHaveBeenCalledWith("second");
  });
});
