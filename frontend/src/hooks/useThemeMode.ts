import { createContext, useContext } from "react";
import type { ResolvedTheme, ThemeMode } from "@/types/theme";

interface ThemeContextValue {
  mode: ThemeMode;
  resolved: ResolvedTheme;
  setMode: (mode: ThemeMode) => void;
}

export const ThemeContext = createContext<ThemeContextValue | null>(null);

export function useThemeMode(): ThemeContextValue {
  const value = useContext(ThemeContext);
  if (!value) {
    throw new Error("useThemeMode нужно вызывать внутри ThemeProvider");
  }
  return value;
}
