import { defineConfig, mergeConfig } from "vitest/config";
import viteConfig from "./vite.config.ts";

export default mergeConfig(
  viteConfig,
  defineConfig({
    test: {
      environment: "jsdom",
      globals: true,
      setupFiles: ["./src/test/setup.ts"],
      css: false,
      // Раннеры GitHub Actions заметно медленнее локальных машин на сценарных тестах с user-event
      testTimeout: 20_000,
      include: ["src/**/*.test.{ts,tsx}"],
      alias: {
        "virtual:pwa-register/react": new URL("./src/test/pwa-register-react.ts", import.meta.url)
          .pathname,
      },
    },
  }),
);
