import { createContext, useContext } from "react";
import type { ToastApi } from "@/types/toast";

export const ToastContext = createContext<ToastApi | null>(null);

export function useToast(): ToastApi {
  const api = useContext(ToastContext);
  if (!api) {
    throw new Error("useToast нужно вызывать внутри ToastProvider");
  }
  return api;
}
