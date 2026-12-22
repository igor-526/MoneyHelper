import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative, resolve } from "node:path";
import { describe, expect, it } from "vitest";

const SRC = resolve(process.cwd(), "src");
const FEATURE_LAYERS = ["app", "hooks", "services", "ui"];
const SHARED_LAYERS = ["api", "hooks", "lib", "types", "ui"];
const FORBIDDEN_DIRECTORIES = ["shared", "widgets", "entities"];
const IMPORT_RE = /^import\s+(type\s+)?[^;]*?from\s+"([^"]+)";/gms;

function sourceFiles(directory: string): string[] {
  return readdirSync(directory, { recursive: true, encoding: "utf-8" })
    .filter((path) => /\.tsx?$/.test(path))
    .map((path) => join(directory, path));
}

function imports(file: string) {
  return [...readFileSync(file, "utf-8").matchAll(IMPORT_RE)].map((match) => ({
    typeOnly: match[1] !== undefined,
    source: match[2] ?? "",
  }));
}

function directories(path: string) {
  return readdirSync(path).filter((name) => statSync(join(path, name)).isDirectory());
}

describe("архитектура frontend", () => {
  it("в фиче только каталоги app, hooks, services и ui", () => {
    const features = join(SRC, "features");
    const violations = readdirSync(features).flatMap((feature) =>
      readdirSync(join(features, feature))
        .filter((name) => !FEATURE_LAYERS.includes(name))
        .map((name) => `features/${feature}/${name}`),
    );

    expect(violations).toEqual([]);
  });

  it("нет каталогов shared, widgets и entities", () => {
    const violations = readdirSync(SRC, { recursive: true, encoding: "utf-8" }).filter(
      (path) =>
        FORBIDDEN_DIRECTORIES.some((name) => path.split(/[\\/]/).includes(name)) &&
        statSync(join(SRC, path)).isDirectory(),
    );

    expect(violations).toEqual([]);
  });

  it("types импортирует только типы", () => {
    const violations = sourceFiles(join(SRC, "types")).flatMap((file) =>
      imports(file)
        .filter((item) => !item.typeOnly)
        .map((item) => `${relative(SRC, file)}: ${item.source}`),
    );

    expect(violations).toEqual([]);
  });

  it("общие слои не импортируют features и app", () => {
    const violations = SHARED_LAYERS.flatMap((layer) => sourceFiles(join(SRC, layer))).flatMap(
      (file) =>
        imports(file)
          .filter((item) => /^@\/(features|app)(\/|$)/.test(item.source))
          .map((item) => `${relative(SRC, file)}: ${item.source}`),
    );

    expect(violations).toEqual([]);
  });

  it("services фич не зависят от React и TanStack Query", () => {
    const features = join(SRC, "features");
    const violations = directories(features)
      .filter((feature) => directories(join(features, feature)).includes("services"))
      .flatMap((feature) => sourceFiles(join(features, feature, "services")))
      .flatMap((file) =>
        imports(file)
          .filter((item) => /^(react|react-dom|@tanstack\/)/.test(item.source))
          .map((item) => `${relative(SRC, file)}: ${item.source}`),
      );

    expect(violations).toEqual([]);
  });
});
