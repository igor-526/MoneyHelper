import { ConfigProvider, theme as antdTheme } from "antd";
import ruRU from "antd/locale/ru_RU";
import { type ReactNode, useCallback, useEffect, useMemo, useState } from "react";
import { useMediaQuery } from "@/hooks/useMediaQuery";
import { ThemeContext } from "@/hooks/useThemeMode";
import { resolveTheme, THEME_COLOR } from "@/lib/theme/mode";
import { localThemeStorage, type ThemeStorage } from "@/lib/theme/storage";
import { APP_TOKENS } from "@/lib/theme/tokens";
import type { ResolvedTheme, ThemeMode } from "@/types/theme";

export const DARK_QUERY = "(prefers-color-scheme: dark)";

function applyToDocument(resolved: ResolvedTheme): void {
  const root = document.documentElement;
  root.setAttribute("data-theme", resolved);
  root.style.colorScheme = resolved;
  // Единый theme-color по текущей теме; media-варианты из index.html нужны только до загрузки JS
  document.querySelectorAll<HTMLMetaElement>('meta[name="theme-color"]').forEach((meta) => {
    meta.removeAttribute("media");
    meta.content = THEME_COLOR[resolved];
  });
}

export function ThemeProvider({
  children,
  storage = localThemeStorage,
}: {
  children: ReactNode;
  storage?: ThemeStorage;
}) {
  const [mode, setModeState] = useState<ThemeMode>(() => storage.get());
  const systemDark = useMediaQuery(DARK_QUERY);
  const resolved = resolveTheme(mode, systemDark);

  useEffect(() => applyToDocument(resolved), [resolved]);

  const setMode = useCallback(
    (next: ThemeMode) => {
      storage.set(next);
      setModeState(next);
    },
    [storage],
  );

  const value = useMemo(() => ({ mode, resolved, setMode }), [mode, resolved, setMode]);
  const algorithm = resolved === "dark" ? antdTheme.darkAlgorithm : antdTheme.defaultAlgorithm;

  return (
    <ThemeContext.Provider value={value}>
      <ConfigProvider locale={ruRU} theme={{ algorithm, token: APP_TOKENS }}>
        {children}
      </ConfigProvider>
    </ThemeContext.Provider>
  );
}
