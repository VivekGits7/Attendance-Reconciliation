import { useEffect, useId, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Info } from "lucide-react";

const GAP = 9;
const EDGE = 8;

// Opens on hover or focus, and on tap for touch screens. Rendered in the body so
// panels and scrolling tab bars cannot clip it.
export function InfoTip({
  label,
  means,
  use,
}: {
  label: string;
  means: string;
  use: string;
}) {
  const id = useId();
  const trigger = useRef<HTMLButtonElement>(null);
  const tip = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState(false);
  const [place, setPlace] = useState<{
    left: number;
    top: number;
    below: boolean;
    arrow: number;
  } | null>(null);

  useLayoutEffect(() => {
    if (!open) {
      setPlace(null);
      return;
    }
    const update = () => {
      const rect = trigger.current?.getBoundingClientRect();
      const box = tip.current;
      if (!rect || !box) return;
      const center = rect.left + rect.width / 2;
      const left = Math.min(
        Math.max(EDGE, center - box.offsetWidth / 2),
        window.innerWidth - box.offsetWidth - EDGE,
      );
      const below = rect.top - box.offsetHeight - GAP < EDGE;
      setPlace({
        left,
        top: below ? rect.bottom + GAP : rect.top - box.offsetHeight - GAP,
        below,
        arrow: center - left,
      });
    };
    update();
    window.addEventListener("resize", update);
    window.addEventListener("scroll", update, true);
    return () => {
      window.removeEventListener("resize", update);
      window.removeEventListener("scroll", update, true);
    };
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const outside = (event: PointerEvent) => {
      if (!trigger.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", outside);
    return () => document.removeEventListener("pointerdown", outside);
  }, [open]);

  return (
    <>
      <button
        ref={trigger}
        type="button"
        className="info-tip"
        aria-label={`What ${label} means`}
        aria-describedby={open ? id : undefined}
        data-open={open || undefined}
        onMouseEnter={() => setOpen(true)}
        onMouseLeave={() => setOpen(false)}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        onClick={() => setOpen(true)}
        onKeyDown={(event) => {
          if (event.key === "Escape") setOpen(false);
        }}
      >
        <Info size={13} aria-hidden />
      </button>
      {open &&
        createPortal(
          <div
            ref={tip}
            id={id}
            role="tooltip"
            className="info-tooltip"
            data-below={place?.below || undefined}
            style={{
              left: place?.left ?? -9999,
              top: place?.top ?? -9999,
              ["--arrow" as string]: `${place?.arrow ?? 0}px`,
            }}
          >
            <strong>{label}</strong>
            <p>{means}</p>
            <p>
              <span>How to use: </span>
              {use}
            </p>
          </div>,
          document.body,
        )}
    </>
  );
}
