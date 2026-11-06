import { useEffect, useId, useState } from "react";
import { createPortal } from "react-dom";
import { Check, ChevronDown } from "lucide-react";
import { usePopover } from "@/hooks/usePopover";
import { cn } from "@/utils/cn";

export interface DropdownOption {
  value: string;
  label: string;
}

export function Dropdown({
  value,
  options,
  onChange,
  ariaLabel,
  disabled = false,
}: {
  value: string;
  options: DropdownOption[];
  onChange: (value: string) => void;
  ariaLabel: string;
  disabled?: boolean;
}) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const { trigger, popup, position, container } = usePopover(open, () => setOpen(false), { minWidth: 0 });
  const selectedIndex = Math.max(0, options.findIndex((option) => option.value === value));
  const selected = options.find((option) => option.value === value);

  useEffect(() => {
    if (!open) return;
    setActive(selectedIndex);
    popup.current?.focus();
    document.getElementById(`${id}-option-${selectedIndex}`)?.scrollIntoView({ block: "nearest" });
  }, [open]);
  useEffect(() => {
    if (disabled) setOpen(false);
  }, [disabled]);

  const dismiss = () => {
    setOpen(false);
    trigger.current?.focus();
  };
  const choose = (option: DropdownOption) => {
    if (option.value !== value) onChange(option.value);
    dismiss();
  };

  return (
    <div className="min-w-0">
      <button
        ref={trigger}
        type="button"
        role="combobox"
        aria-label={ariaLabel}
        aria-expanded={open}
        aria-controls={open ? `${id}-list` : undefined}
        aria-haspopup="listbox"
        disabled={disabled}
        className="flex min-h-[42px] w-full items-center justify-between gap-2 rounded-md border border-border bg-surface px-3 text-left text-xs text-foreground outline-none hover:border-primary/50 focus-visible:ring-2 focus-visible:ring-primary/50 disabled:cursor-not-allowed disabled:opacity-60 disabled:hover:border-border"
        onClick={() => setOpen(!open)}
        onKeyDown={(event) => {
          if (event.key === "ArrowDown" || event.key === "ArrowUp") {
            event.preventDefault();
            setOpen(true);
          }
        }}
      >
        <span className="truncate">{selected?.label ?? value}</span>
        <ChevronDown size={15} className={cn("shrink-0 text-muted-foreground transition-transform", open && "rotate-180")} />
      </button>
      {open && createPortal(
        <div
          ref={popup}
          data-popover
          id={`${id}-list`}
          role="listbox"
          aria-label={ariaLabel}
          aria-activedescendant={`${id}-option-${active}`}
          tabIndex={-1}
          className="fixed z-[70] overflow-y-auto rounded-md border border-border bg-surface p-1 text-foreground shadow-lg outline-none"
          style={{
            left: position.left,
            top: position.top,
            maxHeight: position.maxHeight,
            minWidth: position.width,
            width: "max-content",
            maxWidth: "calc(100vw - 16px)",
          }}
          onKeyDown={(event) => {
            if (event.key === "Escape" || event.key === "Tab") {
              event.preventDefault();
              event.stopPropagation();
              dismiss();
            } else if (event.key === "ArrowDown" || event.key === "ArrowUp" || event.key === "Home" || event.key === "End") {
              event.preventDefault();
              const next = event.key === "Home"
                ? 0
                : event.key === "End"
                  ? options.length - 1
                  : Math.max(0, Math.min(options.length - 1, active + (event.key === "ArrowDown" ? 1 : -1)));
              setActive(next);
              document.getElementById(`${id}-option-${next}`)?.scrollIntoView({ block: "nearest" });
            } else if (event.key === "Enter" || event.key === " ") {
              event.preventDefault();
              const option = options[active];
              if (option) choose(option);
            }
          }}
        >
          {options.map((option, index) => (
            <div
              id={`${id}-option-${index}`}
              key={option.value || "__empty"}
              role="option"
              aria-selected={value === option.value}
              className={cn("flex min-h-7 cursor-pointer items-center justify-between gap-2 rounded px-2 py-1 text-xs hover:bg-muted max-md:min-h-11", active === index && "bg-muted", value === option.value && "font-medium text-primary")}
              onPointerMove={() => setActive(index)}
              onClick={() => choose(option)}
            >
              <span className="whitespace-nowrap">{option.label}</span>
              {value === option.value && <Check size={13} className="shrink-0" />}
            </div>
          ))}
        </div>,
        container,
      )}
    </div>
  );
}
