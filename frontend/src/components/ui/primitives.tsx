import type { ComponentProps, ReactNode } from "react";
import { AlertCircle, Inbox, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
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
export function PageTitle({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight sm:text-3xl">
          {title}
        </h1>
        <p className="mt-2 max-w-3xl text-sm leading-6 text-muted-foreground">
          {description}
        </p>
      </div>
      {action}
    </div>
  );
}
export function Card({
  title,
  subtitle,
  children,
  className,
  action,
  dense = false,
}: {
  title?: string;
  subtitle?: ReactNode;
  dense?: boolean;
  children: ReactNode;
  className?: string;
  action?: ReactNode;
}) {
  return (
    <section
      className={cn(
        "min-w-0 rounded-xl border border-border bg-surface p-5 shadow-xs sm:p-6",
        className,
      )}
    >
      {(title || action) && (
        <div
          className={cn(
            "flex flex-wrap items-center justify-between gap-3",
            dense ? "mb-3" : "mb-5",
          )}
        >
          <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
            <h2 className="text-base font-semibold">{title}</h2>
            {subtitle && (
              <span className="text-xs text-muted-foreground">{subtitle}</span>
            )}
          </div>
          {action}
        </div>
      )}
      {children}
    </section>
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
export function Loading() {
  return (
    <div role="status" className="space-y-3 py-6">
      <span className="sr-only">Loading data</span>
      {[0, 1, 2].map((i) => (
        <div key={i} className="h-14 animate-pulse rounded-lg bg-muted" />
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
    <div className="grid justify-items-center gap-3 px-4 py-12 text-center text-sm text-muted-foreground">
      <Inbox className="size-8 text-muted-foreground/60" />
      <p className="max-w-md leading-6">{message}</p>
    </div>
  );
}
