import { useEffect, useRef, type PointerEvent } from "react";

const HOLD_MS = 550;
const MOVE_TOLERANCE = 10;

export function useOperationHold(onActivate?: () => void) {
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const origin = useRef({ x: 0, y: 0 });
  const consumed = useRef(false);
  const cancel = () => clearTimeout(timer.current);
  useEffect(() => () => clearTimeout(timer.current), []);

  return {
    onPointerDown(event: PointerEvent) {
      if (!event.isPrimary || event.button !== 0) return;
      cancel();
      consumed.current = false;
      if (!onActivate) return;
      origin.current = { x: event.clientX, y: event.clientY };
      timer.current = setTimeout(() => {
        consumed.current = true;
        onActivate();
      }, HOLD_MS);
    },
    onPointerMove(event: PointerEvent) {
      if (
        Math.hypot(event.clientX - origin.current.x, event.clientY - origin.current.y) >
        MOVE_TOLERANCE
      ) {
        cancel();
      }
    },
    onPointerUp: cancel,
    onPointerLeave: cancel,
    onPointerCancel: cancel,
    consumeClick() {
      const handled = consumed.current;
      consumed.current = false;
      return handled;
    },
  };
}
