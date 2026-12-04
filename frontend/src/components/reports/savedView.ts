import type { Schema } from "@/types/contracts";

// URL keys that make up the Non-compliance view: period filters, the employee table and the trend toggle.
const isViewKey = (key: string) =>
  key === "trend" || key.startsWith("period.") || key.startsWith("employees.");
// The report itself, its dates and the page number are not part of the saved view.
const SKIPPED = new Set([
  "period.report_id",
  "period.date_from",
  "period.date_to",
  "employees.offset",
]);

export function captureView(params: URLSearchParams): Record<string, string> {
  return Object.fromEntries(
    [...params.entries()].filter(
      ([key]) => isViewKey(key) && !SKIPPED.has(key),
    ),
  );
}

export function applyView(
  params: URLSearchParams,
  report: Schema<"SavedReportData">,
): URLSearchParams {
  const next = new URLSearchParams(params);
  [...next.keys()].filter(isViewKey).forEach((key) => next.delete(key));
  Object.entries(report.view ?? {}).forEach(([key, value]) =>
    next.set(key, value),
  );
  next.set("period.report_id", report.report_id);
  next.set("period.date_from", report.date_from);
  next.set("period.date_to", report.date_to);
  return next;
}
