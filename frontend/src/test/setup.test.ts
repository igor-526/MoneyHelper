import { describe, expect, it, vi } from "vitest";
import type {} from "vitest/jsdom";

describe("getComputedStyle в jsdom", () => {
  it.each([undefined, null, "", "::-webkit-scrollbar"])(
    "возвращает настоящие стили и их изменения с псевдоэлементом %s без предупреждений",
    (pseudoElement) => {
      const warnSpy = vi.spyOn(console, "warn");
      const errorSpy = vi.spyOn(console, "error");
      const jsdomErrorSpy = vi.fn<(error: Error) => void>();
      jsdom.virtualConsole.on("jsdomError", jsdomErrorSpy);
      const stylesheet = document.createElement("style");
      stylesheet.textContent = ".computed-style-test { width: 123px; color: rgb(12, 34, 56); }";
      const element = document.createElement("div");
      element.className = "computed-style-test";
      document.head.append(stylesheet);
      document.body.append(element);

      try {
        expect(globalThis.getComputedStyle).toBe(window.getComputedStyle);
        const styles =
          pseudoElement === undefined
            ? [getComputedStyle(element), window.getComputedStyle(element)]
            : [
                getComputedStyle(element, pseudoElement),
                window.getComputedStyle(element, pseudoElement),
              ];
        for (const style of styles) {
          expect(style).toBeInstanceOf(CSSStyleDeclaration);
          expect(style.width).toBe("123px");
          expect(style.color).toBe("rgb(12, 34, 56)");
        }

        element.style.width = "234px";
        element.style.color = "rgb(65, 43, 21)";
        const updatedStyles =
          pseudoElement === undefined
            ? [getComputedStyle(element), window.getComputedStyle(element)]
            : [
                getComputedStyle(element, pseudoElement),
                window.getComputedStyle(element, pseudoElement),
              ];
        for (const style of updatedStyles) {
          expect(style.width).toBe("234px");
          expect(style.color).toBe("rgb(65, 43, 21)");
        }

        const messages = [
          ...warnSpy.mock.calls.flat(),
          ...errorSpy.mock.calls.flat(),
          ...jsdomErrorSpy.mock.calls.map(([error]) => error.message),
        ].join("\n");
        expect(messages).not.toMatch(/getComputedStyle.*pseudo/i);
      } finally {
        jsdom.virtualConsole.off("jsdomError", jsdomErrorSpy);
        element.remove();
        stylesheet.remove();
        warnSpy.mockRestore();
        errorSpy.mockRestore();
      }
    },
  );
});
