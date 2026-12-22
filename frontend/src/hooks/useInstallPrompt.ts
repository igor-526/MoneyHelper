import { useCallback, useSyncExternalStore } from "react";
import {
  detectIos,
  detectStandalone,
  getInstallPromptStore,
  type InstallPromptStore,
} from "@/lib/pwa/installPrompt";

export interface InstallPrompt {
  canInstall: boolean;
  install: () => Promise<boolean>;
  isStandalone: boolean;
  isIos: boolean;
}

const NOOP_STORE: InstallPromptStore = {
  subscribe: () => () => undefined,
  getSnapshot: () => false,
  prompt: async () => false,
};

export function useInstallPrompt(
  store: InstallPromptStore = getInstallPromptStore() ?? NOOP_STORE,
): InstallPrompt {
  const canInstall = useSyncExternalStore(store.subscribe, store.getSnapshot, () => false);
  const install = useCallback(() => store.prompt(), [store]);
  return {
    canInstall,
    install,
    isStandalone: detectStandalone(window),
    isIos: detectIos(navigator),
  };
}
