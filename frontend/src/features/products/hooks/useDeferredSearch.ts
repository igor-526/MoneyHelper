import { useEffect, useState } from "react";

/** Откладывает строку поиска, чтобы список не перезапрашивался на каждый символ. */
export function useDeferredSearch(value: string, delayMs = 300): string {
  const [deferred, setDeferred] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setDeferred(value), value.trim() ? delayMs : 0);
    return () => clearTimeout(timer);
  }, [value, delayMs]);
  return deferred;
}
