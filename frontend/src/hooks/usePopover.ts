import { useLayoutEffect, useRef, useState } from "react";

const GAP = 6;
const EDGE = 8;

export function usePopover(
  open: boolean,
  close: () => void,
  {
    minWidth = 280,
    preferredHeight,
    maxHeight: limit = 360,
  }: { minWidth?: number; preferredHeight?: number; maxHeight?: number } = {},
) {
  const trigger = useRef<HTMLButtonElement>(null);
  const popup = useRef<HTMLDivElement>(null);
  const closeRef = useRef(close);
  closeRef.current = close;
  const [position, setPosition] = useState({ left: 0, top: 0, width: 0, maxHeight: limit });
  // Render inside an open modal so its focus trap and outside-click guard treat the popup as part of it.
  const container =
    (open && trigger.current?.closest<HTMLElement>('[role="dialog"]')) || document.body;

  useLayoutEffect(() => {
    if (!open) return;
    const place = () => {
      const rect = trigger.current?.getBoundingClientRect();
      if (!rect) return;
      const width = Math.min(Math.max(rect.width, minWidth), window.innerWidth - EDGE * 2);
      const rendered = Math.min(Math.max(width, popup.current?.offsetWidth ?? 0), window.innerWidth - EDGE * 2);
      const needed = Math.min(limit, preferredHeight ?? popup.current?.scrollHeight ?? limit);
      const below = window.innerHeight - rect.bottom - GAP - EDGE;
      const above = rect.top - GAP - EDGE;
      // Open downward whenever the list fits there, so it never covers the content above the field.
      const downward = below >= needed || below >= above;
      const maxHeight = Math.max(140, Math.min(limit, downward ? below : above));
      setPosition({
        left: Math.min(Math.max(EDGE, rect.left), window.innerWidth - rendered - EDGE),
        top: downward ? rect.bottom + GAP : Math.max(EDGE, rect.top - Math.min(needed, maxHeight) - GAP),
        width,
        maxHeight,
      });
    };
    place();
    const outside = (event: PointerEvent) => {
      if (event.target instanceof Node && !trigger.current?.contains(event.target) && !popup.current?.contains(event.target))
        closeRef.current();
    };
    window.addEventListener("resize", place);
    window.addEventListener("scroll", place, true);
    document.addEventListener("pointerdown", outside);
    return () => {
      window.removeEventListener("resize", place);
      window.removeEventListener("scroll", place, true);
      document.removeEventListener("pointerdown", outside);
    };
  }, [open, minWidth, preferredHeight, limit]);

  return { trigger, popup, position, container };
}
