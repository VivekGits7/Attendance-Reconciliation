import { reportApi } from "@/components/reports/Reportsapi";
import { SearchSelect } from "@/components/ui/SearchSelect";
import type { Schema } from "@/types/contracts";

type SavedReport = Schema<"SavedReportData">;

export function SavedReportInput({
  value,
  selectedLabel,
  revision = 0,
  onChange,
}: {
  value: string;
  selectedLabel?: string;
  revision?: number;
  onChange: (report: SavedReport | null) => void;
}) {
  return (
    <SearchSelect<SavedReport>
      value={value}
      selectedLabel={selectedLabel}
      emptyLabel="Live attendance"
      ariaLabel="Saved reports"
      searchPlaceholder="Search saved reports…"
      noun={["saved report", "saved reports"]}
      emptyText="No saved reports yet. Save a report to see it here."
      scopeKey={String(revision)}
      load={async (search, offset, signal) => {
        const response = await reportApi.saved(
          { search: search || undefined, limit: 50, offset, sort_order: "latest" },
          signal,
        );
        return {
          options: response.data.map((report) => ({
            value: report.report_id,
            label: report.label,
            detail: `${report.date_from} to ${report.date_to}`,
            item: report,
          })),
          total: response.total,
        };
      }}
      onSelect={(option) => onChange(option?.item ?? null)}
    />
  );
}
