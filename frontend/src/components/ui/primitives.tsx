import type { ComponentProps, ReactNode } from "react";
import { AlertCircle, RefreshCw } from "lucide-react";
import { cn } from "@/utils/cn";

export function Input({ className, ...props }: ComponentProps<"input">) {
  return (
    <input
      className={cn(
        "min-h-11 w-full rounded-lg border border-border bg-surface px-3 text-sm outline-none focus:border-primary focus:ring-2 focus:ring-primary/15 disabled:opacity-60",
        className,
      )}
      {...props}
    />
  );
}
export function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: ReactNode;
}) {
  return (
    <label className="grid content-start gap-1.5 text-sm font-medium">
      <span>{label}</span>
      {children}
      {hint && (
        <span className="text-xs font-normal leading-relaxed text-muted-foreground">
          {hint}
        </span>
      )}
    </label>
  );
}
export function Badge({
  children,
  tone = "neutral",
}: {
  children: ReactNode;
  tone?: "neutral" | "good" | "warning";
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full px-2.5 py-1 text-xs font-medium",
        tone === "good"
          ? "bg-emerald-100 text-emerald-900 dark:bg-emerald-950 dark:text-emerald-200"
          : tone === "warning"
            ? "bg-amber-100 text-amber-900 dark:bg-amber-950 dark:text-amber-200"
            : "bg-muted text-muted-foreground",
      )}
    >
      {children}
    </span>
  );
}
export function ErrorNotice({
  error,
  retry,
}: {
  error: string;
  retry?: () => void;
}) {
  return (
    <p
      role="alert"
      className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs leading-5 text-[var(--red)]"
    >
      <AlertCircle className="size-3.5 shrink-0" />
      <span>{error}</span>
      {retry && (
        <button
          type="button"
          onClick={retry}
          className="inline-flex items-center gap-1 font-medium text-[var(--primary)] underline-offset-2 hover:underline"
        >
          <RefreshCw className="size-3" />
          Try again
        </button>
      )}
    </p>
  );
}
// One bar per row that is about to load, so the page does not jump when data arrives.
export function Loading({
  rows = 3,
  fill = false,
}: {
  rows?: number;
  fill?: boolean;
}) {
  return (
    <div
      role="status"
      className={cn("grid content-start gap-2 py-3", fill && "table-skeleton")}
    >
      <span className="sr-only">Loading data</span>
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="h-8 animate-pulse rounded-md bg-muted" />
      ))}
    </div>
  );
}
export function Empty({
  message = "No records match these filters. Try a wider date range or clear your search.",
}: {
  message?: string;
}) {
  return (
    <p className="mx-auto max-w-md px-4 py-8 text-center text-xs leading-5 text-muted-foreground">
      {message}
    </p>
  );
}
