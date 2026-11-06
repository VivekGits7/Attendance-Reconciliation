import { useId, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { Info } from "lucide-react";
import { usePopover } from "@/hooks/usePopover";

export function InfoTip({
  label,
  children,
}: {
  label: string;
  children: ReactNode;
}) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const { trigger, popup, position, container } = usePopover(
    open,
    () => setOpen(false),
    { minWidth: 250, maxHeight: 280 },
  );
  const close = () => {
    setOpen(false);
    trigger.current?.focus();
  };
  return (
    <>
      <button
        ref={trigger}
        type="button"
        aria-label={`What ${label} means`}
        aria-expanded={open}
        aria-controls={open ? id : undefined}
        className="-my-1 inline-grid size-6 shrink-0 place-items-center rounded-full text-muted-foreground hover:bg-muted hover:text-foreground focus-visible:outline-2 focus-visible:outline-primary max-md:size-8"
        onClick={() => setOpen(!open)}
        onKeyDown={(event) => {
          if (event.key === "Escape" && open) {
            event.preventDefault();
            setOpen(false);
          }
        }}
      >
        <Info size={13} aria-hidden />
      </button>
      {open &&
        createPortal(
          <div
            ref={popup}
            id={id}
            data-popover
            role="dialog"
            aria-label={label}
            tabIndex={-1}
            className="fixed z-[70] grid gap-1.5 overflow-y-auto rounded-md border border-border bg-surface px-3 py-2.5 text-xs leading-5 text-foreground shadow-lg outline-none"
            style={{
              left: position.left,
              top: position.top,
              width: position.width,
              maxHeight: position.maxHeight,
            }}
            onKeyDown={(event) => {
              if (event.key === "Escape") {
                event.preventDefault();
                close();
              }
            }}
          >
            <strong className="font-semibold">{label}</strong>
            {children}
          </div>,
          container,
        )}
    </>
  );
}
