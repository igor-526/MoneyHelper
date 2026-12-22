import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { SplitIconButton } from "./SplitIconButton";

describe("SplitIconButton", () => {
  it("без menuItems рендерит одиночную акцентную кнопку", async () => {
    const onClick = vi.fn();
    render(<SplitIconButton label="Добавить" onClick={onClick} />);

    const button = screen.getByRole("button", { name: "Добавить" });
    expect(button).toHaveClass("ant-btn-primary");
    expect(
      screen.queryByRole("button", { name: "Дополнительные действия" }),
    ).not.toBeInTheDocument();

    await userEvent.click(button);
    expect(onClick).toHaveBeenCalledTimes(1);
  });

  it("с непустым menuItems рендерит акцентную основную кнопку и неакцентную кнопку меню", async () => {
    const onClick = vi.fn();
    const onMenuClick = vi.fn();
    render(
      <SplitIconButton
        label="Создать кошелёк"
        onClick={onClick}
        menuLabel="Варианты добавления"
        menuItems={[{ key: "attach", label: "Подключить существующий кошелёк" }]}
        onMenuClick={onMenuClick}
      />,
    );

    const primary = screen.getByRole("button", { name: "Создать кошелёк" });
    const menuButton = screen.getByRole("button", { name: "Варианты добавления" });
    expect(primary).toHaveClass("ant-btn-primary");
    expect(menuButton).toHaveClass("ant-btn-default");
    expect(menuButton).not.toHaveClass("ant-btn-primary");
    expect(menuButton).toHaveAttribute("aria-haspopup", "menu");

    await userEvent.click(primary);
    expect(onClick).toHaveBeenCalledTimes(1);

    await userEvent.click(menuButton);
    await userEvent.click(await screen.findByText("Подключить существующий кошелёк"));
    expect(onMenuClick).toHaveBeenCalledTimes(1);
  });
});
