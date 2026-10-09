import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Download, Check } from "lucide-react";
import { reportApi } from "@/components/reports/Reportsapi";
import { Button } from "@/components/ui/button";
import { Modal } from "@/components/ui/dialog";
import { ErrorNotice, Field, Input } from "@/components/ui/primitives";
import { Dropdown } from "@/components/ui/Dropdown";
import { errorMessage } from "@/redux/axios";
import { showToast } from "@/utils/toast";
import type { FilterValues, Schema } from "@/types/contracts";

export type ReportMode = "save" | "export";

const FINDING_LABELS: Record<string, string> = {
  all_recorded: "All days recorded",
  some_missed: "Some days missed",
  absent_all_days: "All expected days missed",
  not_scheduled: "Not scheduled",
};
const SORT_ORDER_LABELS: Record<string, string> = {
  a_to_z: "ascending",
  z_to_a: "descending",
  latest: "latest first",
  oldest: "oldest first",
};

export function ReportDialog({
  mode,
  scope,
  close,
  onSaved,
  onExported,
}: {
  mode: ReportMode;
  scope: FilterValues;
  close: () => void;
  onSaved: (report: Schema<"SavedReportData">) => void;
  onExported: () => void;
}) {
  const [name, setName] = useState("");
  const [params] = useSearchParams();
  const table = (key: string) => params.get(`employees.${key}`) ?? "";
  const search = table("search").trim();
  const finding = table("finding") as Schema<"Finding"> | "";
  const reviewed = scope.report_id ? table("reviewed") : "";
  const sortBy = (table("sort_by") ||
    "employee_name") as Schema<"ReportEmployeeSortBy">;
  const sortOrder = (table("sort_order") || "a_to_z") as Schema<"SortOrder">;
  const [format, setFormat] = useState<Schema<"ExportFormat">>("pdf");
  const [attention, setAttention] = useState(
    table("needs_attention") === "true",
  );
  const applied = [
    search && `Search: ${search}`,
    finding && `Finding: ${FINDING_LABELS[finding] ?? finding}`,
    reviewed && (reviewed === "true" ? "Reviewed only" : "Not reviewed only"),
    `Sorted by ${sortBy.replaceAll("_", " ")}, ${SORT_ORDER_LABELS[sortOrder] ?? sortOrder}`,
  ].filter(Boolean) as string[];
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  return (
    <>
      <Modal
        open
        onOpenChange={(value) => {
          if (!value && !busy) close();
        }}
        title={
          mode === "save"
            ? "Save this report for review"
            : "Export attendance report"
        }
        description={`${scope.date_from} — ${scope.date_to}${scope.manager_name ? ` · ${scope.manager_name}` : " · All teams"}`}
      >
        <form
          className="mx-auto max-w-xl space-y-5"
          onSubmit={async (event) => {
            event.preventDefault();
            setBusy(true);
            setError("");
            try {
              if (mode === "save") {
                const response = await reportApi.save({
                  date_from: scope.date_from,
                  date_to: scope.date_to,
                  label: name.trim() || null,
                });
                onSaved(response.data);
                showToast("Report saved. You can now record HR reviews.");
              } else {
                await reportApi.export({
                  date_from: scope.date_from,
                  date_to: scope.date_to,
                  report_id: scope.report_id || null,
                  manager_name: scope.manager_name || null,
                  format,
                  needs_attention_only: attention,
                  search: search || null,
                  finding: finding || null,
                  reviewed: reviewed ? reviewed === "true" : null,
                  sort_by: sortBy,
                  sort_order: sortOrder,
                });
                onExported();
                showToast("Your report is ready to download.");
              }
              close();
            } catch (reason) {
              setError(errorMessage(reason));
            } finally {
              setBusy(false);
            }
          }}
        >
          {mode === "save" ? (
            <>
              <Field
                label="Report name"
                hint="Optional. Give this period a name you’ll recognise."
              >
                <Input
                  placeholder="e.g. October · Week 1"
                  maxLength={200}
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                />
              </Field>
              <p className="text-sm leading-6 text-muted-foreground">
                A snapshot keeps attendance for all teams at the time you save.
                HR reviews and notes stay attached to this report.
              </p>
            </>
          ) : (
            <>
              <Field label="File format">
                <Dropdown
                  ariaLabel="File format"
                  value={format}
                  onChange={(value) => setFormat(value as typeof format)}
                  options={[
                    {
                      value: "pdf",
                      label: "PDF · Dashboard look, ready to share",
                    },
                    {
                      value: "xlsx",
                      label:
                        "Excel · Every section, one sheet each, with daily punches",
                    },
                    {
                      value: "csv",
                      label: "CSV · Every section in one file",
                    },
                  ]}
                />
              </Field>
              <div className="export-scope">
                <span>Employee list follows your current table view</span>
                <ul>
                  {applied.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </div>
              <label className="flex min-h-11 items-center gap-3 text-sm">
                <input
                  type="checkbox"
                  className="size-4 accent-primary"
                  checked={attention}
                  onChange={(e) => setAttention(e.target.checked)}
                />{" "}
                Only include employees who need attention
              </label>
            </>
          )}
          {error && <ErrorNotice error={error} />}
          <Button type="submit" busy={busy}>
            {mode === "save" ? <Check size={16} /> : <Download size={16} />}
            {mode === "save" ? "Save & start reviewing" : "Download report"}
          </Button>
        </form>
      </Modal>
    </>
  );
}
