// Closes a popover or menu: Escape closes it and gives focus back to the button that opened it;
// a press outside closes it. "box" is the element that holds both the button and the popover.

import { useEffect, type RefObject } from "react";

export function useDismiss(
  open: boolean,
  close: () => void,
  box: RefObject<HTMLElement | null>,
  trigger: RefObject<HTMLElement | null>,
) {
  useEffect(() => {
    if (!open) return;
    function onKey(event: KeyboardEvent) {
      if (event.key !== "Escape") return;
      event.stopPropagation(); // one Escape closes one thing
      close();
      trigger.current?.focus();
    }
    function onPointer(event: PointerEvent) {
      if (!box.current?.contains(event.target as Node)) close();
    }
    // "capture" so this runs before the drawer's own Escape handling on window
    window.addEventListener("keydown", onKey, true);
    window.addEventListener("pointerdown", onPointer);
    return () => {
      window.removeEventListener("keydown", onKey, true);
      window.removeEventListener("pointerdown", onPointer);
    };
  }, [open, close, box, trigger]);
}
