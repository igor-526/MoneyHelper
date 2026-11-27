import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { DARK_QUERY, ThemeProvider } from "@/shared/ui/theme/ThemeProvider";
import type { ThemeMode } from "@/shared/ui/theme/mode";
import { setMedia } from "@/test/matchMedia";
import { ThemeSwitch } from "./ThemeSwitch";

describe("ThemeSwitch", () => {
  it("три сегмента переключают настройку и применяют выбранную тему", async () => {
    setMedia(DARK_QUERY, false);
    let savedMode: ThemeMode = "system";
    render(
      <ThemeProvider storage={{ get: () => savedMode, set: (mode) => (savedMode = mode) }}>
        <ThemeSwitch />
      </ThemeProvider>,
    );

    const auto = screen.getByRole("radio", { name: "Авто" });
    const light = screen.getByRole("radio", { name: "Светлая" });
    const dark = screen.getByRole("radio", { name: "Тёмная" });

    expect(auto).toBeChecked();
    await userEvent.click(screen.getByTitle("Тёмная"));
    expect(dark).toBeChecked();
    expect(savedMode).toBe("dark");
    expect(document.documentElement).toHaveAttribute("data-theme", "dark");

    await userEvent.click(screen.getByTitle("Светлая"));
    expect(light).toBeChecked();
    expect(savedMode).toBe("light");

    await userEvent.click(screen.getByTitle("Авто"));

    expect(auto).toBeChecked();
    expect(savedMode).toBe("system");
    expect(document.documentElement).toHaveAttribute("data-theme", "light");
  });
});
