import { useEffect, useId, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Check, ChevronDown, LoaderCircle, Search } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/primitives";
import { usePopover } from "@/hooks/usePopover";
import { errorMessage } from "@/redux/axios";
import { cn } from "@/utils/cn";

export interface SearchOption<T = undefined> {
  value: string;
  label: string;
  detail?: string;
  item?: T;
}

export interface SearchPage<T> {
  options: SearchOption<T>[];
  total: number;
}

export function SearchSelect<T = undefined>({
  value,
  selectedLabel,
  emptyLabel,
  ariaLabel,
  searchPlaceholder,
  noun,
  emptyText,
  scopeKey = "",
  disabled = false,
  load,
  onSelect,
}: {
  value: string;
  selectedLabel?: string;
  emptyLabel: string;
  ariaLabel: string;
  searchPlaceholder: string;
  noun: [string, string];
  emptyText: string;
  scopeKey?: string;
  disabled?: boolean;
  load: (search: string, offset: number, signal: AbortSignal) => Promise<SearchPage<T>>;
  onSelect: (option: SearchOption<T> | null) => void;
}) {
  const id = useId();
  const searchInput = useRef<HTMLInputElement>(null);
  const controller = useRef<AbortController | null>(null);
  const loadRef = useRef(load);
  loadRef.current = load;
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState("");
  const [items, setItems] = useState<SearchOption<T>[]>([]);
  const [total, setTotal] = useState(0);
  const [active, setActive] = useState(0);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [revision, setRevision] = useState(0);
  const { trigger, popup, position, container } = usePopover(open, () => setOpen(false), { preferredHeight: 300 });
  const [singular, plural] = noun;

  useEffect(() => {
    if (!open) return;
    const request = new AbortController();
    controller.current = request;
    setItems([]);
    setTotal(0);
    setActive(0);
    setLoading(true);
    setError("");
    const timer = window.setTimeout(async () => {
      try {
        const page = await loadRef.current(search.trim(), 0, request.signal);
        if (!request.signal.aborted) {
          setItems(page.options);
          setTotal(page.total);
        }
      } catch (reason) {
        if (!request.signal.aborted) setError(errorMessage(reason));
      } finally {
        if (!request.signal.aborted) setLoading(false);
      }
    }, 250);
    return () => {
      window.clearTimeout(timer);
      request.abort();
    };
  }, [open, search, scopeKey, revision]);

  useEffect(() => {
    if (open) searchInput.current?.focus();
  }, [open]);

  useEffect(() => {
    if (disabled) setOpen(false);
  }, [disabled]);

  const options: SearchOption<T>[] = [{ value: "", label: emptyLabel }, ...items];
  const choose = (option: SearchOption<T>) => {
    onSelect(option.value ? option : null);
    setOpen(false);
    setSearch("");
    trigger.current?.focus();
  };
  const showMore = async () => {
    const request = controller.current;
    if (!request || request.signal.aborted) return;
    setLoading(true);
    try {
      const page = await loadRef.current(search.trim(), items.length, request.signal);
      if (!request.signal.aborted) {
        setItems((previous) => [...previous, ...page.options]);
        setTotal(page.total);
      }
    } catch (reason) {
      if (!request.signal.aborted) setError(errorMessage(reason));
    } finally {
      if (!request.signal.aborted) setLoading(false);
    }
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
        onClick={() => { setSearch(""); setOpen(!open); }}
        onKeyDown={(event) => {
          if (event.key === "ArrowDown" || event.key === "ArrowUp") {
            event.preventDefault();
            setSearch("");
            setOpen(true);
          }
        }}
      >
        <span className={cn("truncate", !value && "text-muted-foreground")}>
          {value ? selectedLabel || value : emptyLabel}
        </span>
        <ChevronDown size={15} className={cn("shrink-0 text-muted-foreground transition-transform", open && "rotate-180")} />
      </button>
      {open && createPortal(
        <div
          ref={popup}
          data-popover
          className="fixed z-[70] flex flex-col overflow-hidden rounded-md border border-border bg-surface text-foreground shadow-lg"
          style={position}
          onKeyDown={(event) => {
            if (event.key === "Escape") {
              event.preventDefault();
              event.stopPropagation();
              setOpen(false);
              trigger.current?.focus();
            } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
              event.preventDefault();
              const next = Math.max(0, Math.min(options.length - 1, active + (event.key === "ArrowDown" ? 1 : -1)));
              setActive(next);
              document.getElementById(`${id}-option-${next}`)?.scrollIntoView({ block: "nearest" });
            } else if (event.key === "Enter" && event.target === searchInput.current) {
              event.preventDefault();
              const option = options[active];
              if (option) choose(option);
            } else if (event.key === "Tab") {
              event.preventDefault();
              setOpen(false);
              trigger.current?.focus();
            }
          }}
        >
          <div className="relative shrink-0 border-b border-border p-1">
            <Search size={13} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
            <Input
              ref={searchInput}
              aria-label={searchPlaceholder}
              aria-controls={`${id}-list`}
              aria-activedescendant={`${id}-option-${active}`}
              className="min-h-8 rounded pl-7 text-xs max-md:min-h-11"
              placeholder={searchPlaceholder}
              autoComplete="off"
              maxLength={200}
              value={search}
              onChange={(event) => { setSearch(event.target.value); setLoading(true); }}
            />
          </div>
          <div id={`${id}-list`} role="listbox" aria-label={ariaLabel} aria-busy={loading} className="min-h-0 overflow-y-auto p-1">
            {options.map((option, index) => (
              <button
                id={`${id}-option-${index}`}
                key={option.value || "__empty"}
                type="button"
                role="option"
                aria-selected={value === option.value}
                tabIndex={-1}
                className={cn("flex min-h-7 w-full items-center justify-between gap-2 rounded px-2 py-1 text-left text-xs hover:bg-muted max-md:min-h-11", active === index && "bg-muted", value === option.value && "font-medium text-primary")}
                onPointerMove={() => setActive(index)}
                onClick={() => choose(option)}
              >
                <span className="min-w-0">
                  <span className="block truncate">{option.label}</span>
                  {option.detail && <span className="block truncate text-[10.5px] font-normal text-muted-foreground">{option.detail}</span>}
                </span>
                {value === option.value && <Check size={13} className="shrink-0" />}
              </button>
            ))}
          </div>
          <div role="status" className="shrink-0 border-t border-border px-2 py-1.5 text-[11px] text-muted-foreground">
            {loading ? (
              <span className="flex items-center gap-2"><LoaderCircle size={13} className="animate-spin" /> Finding {plural}…</span>
            ) : error ? (
              <div className="space-y-1">
                <p>{error}</p>
                <Button variant="ghost" className="min-h-8 px-2 text-xs" onClick={() => setRevision((previous) => previous + 1)}>Retry</Button>
              </div>
            ) : items.length === 0 ? (
              search.trim() ? `No matching ${plural}. Try another search.` : emptyText
            ) : items.length < total ? (
              <Button variant="ghost" className="min-h-8 w-full text-xs" onClick={showMore}>Show more {plural}</Button>
            ) : (
              `${total} ${total === 1 ? singular : plural} found`
            )}
          </div>
        </div>,
        container,
      )}
    </div>
  );
}
