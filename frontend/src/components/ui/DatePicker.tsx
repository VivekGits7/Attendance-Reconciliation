import { useEffect, useId, useState } from "react";
import { createPortal } from "react-dom";
import { CalendarDays, ChevronLeft, ChevronRight } from "lucide-react";
import { usePopover } from "@/hooks/usePopover";
import { cn } from "@/utils/cn";

const WEEKDAYS = ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"];
const MONTHS = [
  "Jan",
  "Feb",
  "Mar",
  "Apr",
  "May",
  "Jun",
  "Jul",
  "Aug",
  "Sep",
  "Oct",
  "Nov",
  "Dec",
];

const pad = (value: number) => String(value).padStart(2, "0");
const toIso = (date: Date) =>
  `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
const fromIso = (value: string) => {
  const [year, month, day] = value.split("-").map(Number);
  return new Date(year, month - 1, day);
};
const isIso = (value?: string) =>
  Boolean(value && /^\d{4}-\d{2}-\d{2}$/.test(value));
const addDays = (value: string, days: number) => {
  const date = fromIso(value);
  date.setDate(date.getDate() + days);
  return toIso(date);
};
const addMonths = (value: string, months: number) => {
  const date = fromIso(value);
  const day = date.getDate();
  date.setDate(1);
  date.setMonth(date.getMonth() + months);
  const last = new Date(date.getFullYear(), date.getMonth() + 1, 0).getDate();
  date.setDate(Math.min(day, last));
  return toIso(date);
};
const display = (value: string) =>
  fromIso(value).toLocaleDateString("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });

export function DatePicker({
  value,
  onChange,
  min,
  max,
  range,
  disabled = false,
  required = false,
  ariaLabel,
  placeholder = "Select a date",
}: {
  value: string;
  onChange: (value: string) => void;
  min?: string;
  max?: string;
  range?: [string | undefined, string | undefined];
  disabled?: boolean;
  required?: boolean;
  ariaLabel: string;
  placeholder?: string;
}) {
  const id = useId();
  const today = toIso(new Date());
  const [open, setOpen] = useState(false);
  const [view, setView] = useState<"days" | "months">("days");
  const [active, setActive] = useState(today);
  const { trigger, popup, position, container } = usePopover(
    open,
    () => setOpen(false),
    { minWidth: 288, maxHeight: 420 },
  );
  const lower = isIso(min) ? min : undefined;
  const upper = isIso(max) ? max : undefined;
  const blocked = (day: string) =>
    Boolean((lower && day < lower) || (upper && day > upper));
  const clamp = (day: string) =>
    lower && day < lower ? lower : upper && day > upper ? upper : day;

  useEffect(() => {
    if (!open) return;
    setView("days");
    setActive(clamp(isIso(value) ? value : today));
    popup.current?.focus();
  }, [open]);
  useEffect(() => {
    if (disabled) setOpen(false);
  }, [disabled]);

  const dismiss = () => {
    setOpen(false);
    trigger.current?.focus();
  };
  const choose = (day: string) => {
    if (blocked(day)) return;
    if (day !== value) onChange(day);
    dismiss();
  };

  const cursor = fromIso(active);
  const first = new Date(cursor.getFullYear(), cursor.getMonth(), 1);
  const start = toIso(
    new Date(
      first.getFullYear(),
      first.getMonth(),
      1 - ((first.getDay() + 6) % 7),
    ),
  );
  const days = Array.from({ length: 42 }, (_, index) => addDays(start, index));
  const [rangeFrom, rangeTo] = range ?? [];
  const inRange = (day: string) =>
    isIso(rangeFrom) && isIso(rangeTo) && day >= rangeFrom! && day <= rangeTo!;
  const monthTitle = cursor.toLocaleDateString("en-IN", {
    month: "long",
    year: "numeric",
  });
  const monthBlocked = (month: number) => {
    const firstDay = toIso(new Date(cursor.getFullYear(), month, 1));
    const lastDay = toIso(new Date(cursor.getFullYear(), month + 1, 0));
    return Boolean((upper && firstDay > upper) || (lower && lastDay < lower));
  };

  const onKeyDown = (event: React.KeyboardEvent) => {
    if (event.key === "Escape" || event.key === "Tab") {
      event.preventDefault();
      event.stopPropagation();
      if (view === "months" && event.key === "Escape") setView("days");
      else dismiss();
      return;
    }
    if (view === "months") return;
    const moves: Record<string, () => string> = {
      ArrowLeft: () => addDays(active, -1),
      ArrowRight: () => addDays(active, 1),
      ArrowUp: () => addDays(active, -7),
      ArrowDown: () => addDays(active, 7),
      PageUp: () => addMonths(active, event.shiftKey ? -12 : -1),
      PageDown: () => addMonths(active, event.shiftKey ? 12 : 1),
      Home: () => addDays(active, -((fromIso(active).getDay() + 6) % 7)),
      End: () => addDays(active, 6 - ((fromIso(active).getDay() + 6) % 7)),
    };
    if (moves[event.key]) {
      event.preventDefault();
      setActive(clamp(moves[event.key]()));
    } else if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      choose(active);
    }
  };

  return (
    <div className="relative min-w-0">
      <button
        ref={trigger}
        type="button"
        aria-label={`${ariaLabel}${isIso(value) ? `, ${display(value)}` : ""}`}
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-controls={open ? `${id}-calendar` : undefined}
        disabled={disabled}
        className="relative z-[1] flex min-h-[42px] w-full items-center justify-between gap-2 rounded-md border border-border bg-surface px-3 text-left text-xs text-foreground outline-none hover:border-primary/50 focus-visible:ring-2 focus-visible:ring-primary/50 disabled:cursor-not-allowed disabled:opacity-60 disabled:hover:border-border"
        onClick={() => setOpen(!open)}
        onKeyDown={(event) => {
          if (event.key === "ArrowDown") {
            event.preventDefault();
            setOpen(true);
          }
        }}
      >
        <span
          className={cn("truncate", !isIso(value) && "text-muted-foreground")}
        >
          {isIso(value) ? display(value) : placeholder}
        </span>
        <CalendarDays
          size={15}
          className={cn(
            "shrink-0 text-muted-foreground",
            open && "text-primary",
          )}
        />
      </button>
      {required && (
        <input
          tabIndex={-1}
          aria-hidden
          required
          value={value}
          onChange={() => undefined}
          onFocus={() => trigger.current?.focus()}
          className="pointer-events-none absolute inset-0 opacity-0"
        />
      )}
      {open &&
        createPortal(
          <div
            ref={popup}
            data-popover
            id={`${id}-calendar`}
            role="dialog"
            aria-label={ariaLabel}
            tabIndex={-1}
            className="fixed z-[70] overflow-y-auto rounded-lg border border-border bg-surface p-3 text-foreground shadow-xl outline-none"
            style={{
              left: position.left,
              top: position.top,
              width: position.width,
              maxHeight: position.maxHeight,
            }}
            onKeyDown={onKeyDown}
          >
            <div className="mb-2 flex items-center justify-between gap-2">
              <button
                type="button"
                className="flex min-h-9 items-center gap-1 rounded-md px-2 text-sm font-semibold hover:bg-muted"
                aria-label={
                  view === "days" ? "Choose month and year" : "Back to days"
                }
                onClick={() => setView(view === "days" ? "months" : "days")}
              >
                {view === "days" ? monthTitle : cursor.getFullYear()}
              </button>
              <div className="flex items-center gap-1">
                <button
                  type="button"
                  aria-label={
                    view === "days" ? "Previous month" : "Previous year"
                  }
                  className="grid size-9 place-items-center rounded-md text-muted-foreground hover:bg-muted hover:text-foreground"
                  onClick={() =>
                    setActive(addMonths(active, view === "days" ? -1 : -12))
                  }
                >
                  <ChevronLeft size={16} />
                </button>
                <button
                  type="button"
                  aria-label={view === "days" ? "Next month" : "Next year"}
                  className="grid size-9 place-items-center rounded-md text-muted-foreground hover:bg-muted hover:text-foreground"
                  onClick={() =>
                    setActive(addMonths(active, view === "days" ? 1 : 12))
                  }
                >
                  <ChevronRight size={16} />
                </button>
              </div>
            </div>
            {view === "days" ? (
              <div
                role="grid"
                aria-label={monthTitle}
                aria-activedescendant={`${id}-${active}`}
              >
                <div role="row" className="grid grid-cols-7">
                  {WEEKDAYS.map((day) => (
                    <span
                      key={day}
                      role="columnheader"
                      className="grid h-7 place-items-center text-[11px] font-medium text-muted-foreground"
                    >
                      {day}
                    </span>
                  ))}
                </div>
                {Array.from({ length: 6 }, (_, week) => (
                  <div role="row" key={week} className="grid grid-cols-7">
                    {days.slice(week * 7, week * 7 + 7).map((day) => {
                      const date = fromIso(day);
                      const outside = date.getMonth() !== cursor.getMonth();
                      const selected = day === value;
                      const off = blocked(day);
                      return (
                        <div
                          key={day}
                          id={`${id}-${day}`}
                          role="gridcell"
                          aria-selected={selected}
                          aria-disabled={off || undefined}
                          className={cn(
                            "my-0.5 grid h-8 cursor-pointer place-items-center text-xs tabular-nums",
                            inRange(day) && !selected && "bg-primary/10",
                            day === rangeFrom && "rounded-l-md",
                            day === rangeTo && "rounded-r-md",
                          )}
                          onPointerMove={() =>
                            !off && !outside && setActive(day)
                          }
                          onClick={() => choose(day)}
                        >
                          <span
                            className={cn(
                              "grid size-8 place-items-center rounded-md",
                              outside && "text-muted-foreground/60",
                              outside && !off && !selected && "hover:bg-muted",
                              day === active && !selected && "bg-muted",
                              day === today &&
                                !selected &&
                                "font-semibold text-primary ring-1 ring-inset ring-primary/40",
                              selected &&
                                "bg-primary font-semibold text-white dark:text-slate-950",
                              off &&
                                "cursor-not-allowed line-through opacity-35",
                            )}
                          >
                            {date.getDate()}
                          </span>
                        </div>
                      );
                    })}
                  </div>
                ))}
              </div>
            ) : (
              <div className="grid grid-cols-3 gap-1.5 py-1">
                {MONTHS.map((month, index) => {
                  const current = index === cursor.getMonth();
                  const off = monthBlocked(index);
                  return (
                    <button
                      key={month}
                      type="button"
                      disabled={off}
                      className={cn(
                        "min-h-10 rounded-md text-xs hover:bg-muted disabled:cursor-not-allowed disabled:opacity-35",
                        current &&
                          "bg-primary font-semibold text-white dark:text-slate-950 hover:bg-primary",
                      )}
                      onClick={() => {
                        setActive(
                          clamp(addMonths(active, index - cursor.getMonth())),
                        );
                        setView("days");
                      }}
                    >
                      {month}
                    </button>
                  );
                })}
              </div>
            )}
            <div className="mt-2 flex items-center justify-between border-t border-border pt-2">
              {required ? (
                <span />
              ) : (
                <button
                  type="button"
                  className="min-h-8 rounded-md px-2 text-xs text-muted-foreground hover:bg-muted hover:text-foreground"
                  onClick={() => {
                    if (value) onChange("");
                    dismiss();
                  }}
                >
                  Clear
                </button>
              )}
              <button
                type="button"
                disabled={blocked(today)}
                className="min-h-8 rounded-md px-2 text-xs font-medium text-primary hover:bg-primary/10 disabled:cursor-not-allowed disabled:opacity-40"
                onClick={() => choose(today)}
              >
                Today
              </button>
            </div>
          </div>,
          container,
        )}
    </div>
  );
}
