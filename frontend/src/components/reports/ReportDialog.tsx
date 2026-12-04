import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Download, Check } from "lucide-react";
import { reportApi } from "@/components/reports/Reportsapi";
import { captureView } from "@/components/reports/savedView";
import { Button } from "@/components/ui/button";
import { Modal } from "@/components/ui/dialog";
import { ErrorNotice, Field, Input } from "@/components/ui/primitives";
import { Dropdown } from "@/components/ui/Dropdown";
import { EMPLOYEE_DEFAULTS } from "@/components/dashboard/AttendanceTable";
import {
  EXCEPTIONS,
  type ExceptionType,
} from "@/components/dashboard/ExceptionTags";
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

const shortDate = (value: string) =>
  new Date(`${value}T00:00:00`).toLocaleDateString("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });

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
  const table = (key: string) =>
    params.get(`employees.${key}`) ?? EMPLOYEE_DEFAULTS[key] ?? "";
  const search = table("search").trim();
  const finding = table("finding") as Schema<"Finding"> | "";
  const reviewed = scope.report_id ? table("reviewed") : "";
  const sortBy = (table("sort_by") ||
    "employee_name") as Schema<"ReportEmployeeSortBy">;
  const sortOrder = (table("sort_order") || "a_to_z") as Schema<"SortOrder">;
  const exceptionType = table("exception_type") as ExceptionType | "";
  const hasExceptions = table("has_exceptions");
  const actionStatus = table("action_status") as Schema<"ActionStatus"> | "";
  const trendView = (
    params.get("trend") === "monthly" ? "monthly" : "weekly"
  ) as Schema<"TrendView">;
  const [view, setView] = useState<Schema<"ExportView">>("full");
  const [format, setFormat] = useState<Schema<"ExportFormat">>("pdf");
  const [attention, setAttention] = useState(
    table("needs_attention") === "true",
  );
  const applied = [
    search && `Search: ${search}`,
    finding && `Finding: ${FINDING_LABELS[finding] ?? finding}`,
    reviewed && (reviewed === "true" ? "Reviewed only" : "Not reviewed only"),
    hasExceptions === "true" && "People with exceptions",
    exceptionType &&
      `Exception: ${EXCEPTIONS.find((item) => item.value === exceptionType)?.label}`,
    actionStatus && `Action: ${actionStatus}`,
    ...(
      [
        ["Leader", scope.leader],
        ["Department", scope.department],
        ["Category", scope.category],
        ["BU", scope.business_unit],
        ["Level", scope.level],
        ["Office", scope.office_location],
      ] as const
    )
      .filter(([, value]) => value)
      .map(([name, value]) => `${name}: ${value}`),
    `Sorted by ${sortBy.replaceAll("_", " ")}, ${SORT_ORDER_LABELS[sortOrder] ?? sortOrder}`,
    `Trend: ${trendView === "monthly" ? "Month" : "Week"}`,
  ].filter(Boolean) as string[];
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  return (
    <>
      <Modal
        open
        size="sm"
        onOpenChange={(value) => {
          if (!value && !busy) close();
        }}
        title={
          mode === "save"
            ? "Save this report for review"
            : "Export attendance report"
        }
        description={`${shortDate(scope.date_from)} to ${shortDate(scope.date_to)} · ${scope.manager_name || "All teams"}`}
      >
        <form
          className="space-y-3"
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
                  view: captureView(params),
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
                  view,
                  leader: scope.leader || null,
                  department: scope.department || null,
                  category: scope.category || null,
                  business_unit: scope.business_unit || null,
                  level: scope.level || null,
                  office_location: scope.office_location || null,
                  exception_type: exceptionType || null,
                  has_exceptions: hasExceptions
                    ? hasExceptions === "true"
                    : null,
                  action_status: actionStatus || null,
                  trend_view: trendView,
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
              <p className="text-xs leading-5 text-muted-foreground">
                This becomes the shared version of the period, so settle remark
                decisions first. It keeps attendance for all teams as it is now,
                and manager packs are made from it.
              </p>
              <p className="text-xs leading-5 text-muted-foreground">
                Opening it later brings back this view:{" "}
                {[
                  scope.manager_name && `Manager: ${scope.manager_name}`,
                  ...applied,
                ]
                  .filter(Boolean)
                  .join(" · ")}
              </p>
            </>
          ) : (
            <>
              <Field label="Report">
                <Dropdown
                  ariaLabel="Report"
                  value={view}
                  onChange={(value) => {
                    setView(value as typeof view);
                    if (value === "leader_summary" && format === "pdf")
                      setFormat("xlsx");
                  }}
                  options={[
                    {
                      value: "full",
                      label: "Full report · Every section with daily records",
                    },
                    {
                      value: "leader_summary",
                      label: "Leader summary · Managers, categories and trend",
                    },
                  ]}
                />
              </Field>
              <Field label="File format">
                <Dropdown
                  ariaLabel="File format"
                  value={format}
                  onChange={(value) => setFormat(value as typeof format)}
                  options={[
                    ...(view === "full"
                      ? [
                          {
                            value: "pdf",
                            label: "PDF · Ready to share",
                          },
                        ]
                      : []),
                    {
                      value: "xlsx",
                      label: "Excel · Editable, one sheet per section",
                    },
                    {
                      value: "csv",
                      label: "CSV · Every section in one file",
                    },
                  ]}
                />
              </Field>
              <p className="text-xs leading-5 text-muted-foreground">
                Employee list follows your current table view:{" "}
                {applied.join(" · ")}
              </p>
              <label className="flex min-h-7 items-center gap-2 text-xs max-md:min-h-11">
                <input
                  type="checkbox"
                  className="size-3.5 accent-primary"
                  checked={attention}
                  onChange={(e) => setAttention(e.target.checked)}
                />{" "}
                Only include employees who need attention
              </label>
            </>
          )}
          {error && <ErrorNotice error={error} />}
          <div className="dialog-actions">
            <Button type="submit" busy={busy}>
              {mode === "save" ? <Check size={14} /> : <Download size={14} />}
              {mode === "save" ? "Save & start reviewing" : "Download report"}
            </Button>
          </div>
        </form>
      </Modal>
    </>
  );
}
