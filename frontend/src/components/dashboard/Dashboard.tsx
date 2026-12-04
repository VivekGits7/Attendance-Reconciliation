import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  ArrowRight,
  BookmarkPlus,
  Download,
  FileStack,
  History,
  Upload,
} from "lucide-react";
import { reportApi } from "@/components/reports/Reportsapi";
import { punchApi } from "@/components/punches/Punchesapi";
import {
  ReportDialog,
  type ReportMode,
} from "@/components/reports/ReportDialog";
import { ManagerPacksDialog } from "@/components/reports/ManagerPacksDialog";
import { SavedReportInput } from "@/components/reports/SavedReportInput";
import { applyView } from "@/components/reports/savedView";
import {
  AttendanceTable,
  ExceptionFilters,
} from "@/components/dashboard/AttendanceTable";
import { CUT_NAMES, FilterBar } from "@/components/dashboard/FilterBar";
import { KpiStrip } from "@/components/dashboard/KpiStrip";
import { MiniCharts } from "@/components/dashboard/MiniCharts";
import HrReview from "@/components/remarks/HrReview";
import SourceRecords from "@/components/records/SourceRecords";
import Holidays from "@/components/holidays/Holidays";
import Activity from "@/components/activity/Activity";
import {
  ImportDialog,
  type ImportKind,
} from "@/components/records/ImportDialog";
import { ResourceList, useFilters } from "@/components/ui/resourceList";
import { Modal } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { ErrorNotice } from "@/components/ui/primitives";
import { DatePicker } from "@/components/ui/DatePicker";
import { useAutoFilters } from "@/hooks/useAutoFilters";
import { useResource } from "@/hooks/useResource";
import { queryFor } from "@/utils/api";
import { lastMonth, percent } from "@/utils/format";
import type { Schema } from "@/types/contracts";

export default function Dashboard() {
  const [scope, setScope] = useFilters("/api/reports/dashboard", "period", {
    ...lastMonth(),
    manager_name: "",
    report_id: "",
  });
  const [revision, setRevision] = useState(0);
  const [importing, setImporting] = useState<ImportKind | null>(null);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [packsOpen, setPacksOpen] = useState(false);
  const [reportMode, setReportMode] = useState<ReportMode | null>(null);
  const refresh = () => setRevision((value) => value + 1);
  const scopeKey = JSON.stringify(scope);
  const { draft, error, update } = useAutoFilters(scope, setScope, (next) => {
    queryFor("/api/reports/dashboard", next);
  });
  const [params, setParams] = useSearchParams();
  const datesPicked =
    params.has("period.date_from") || Boolean(params.get("period.report_id"));
  const imports = useResource(
    (signal) => punchApi.imports({ limit: 1, sort_order: "latest" }, signal),
    String(revision),
  );
  const latestImport = imports.data?.data[0];
  const waitingForDefault = !datesPicked && imports.loading;
  const defaultPeriod = () =>
    latestImport
      ? { date_from: latestImport.date_from, date_to: latestImport.date_to }
      : lastMonth();
  useEffect(() => {
    if (datesPicked || imports.loading || !latestImport) return;
    setScope({ ...scope, ...defaultPeriod(), report_id: "" });
  }, [datesPicked, imports.loading]);
  const resource = useResource(
    (signal) =>
      waitingForDefault
        ? new Promise<never>(() => undefined)
        : reportApi.dashboard(
            queryFor("/api/reports/dashboard", scope),
            signal,
          ),
    `${scopeKey}${revision}${waitingForDefault}`,
  );
  const months = useResource(
    (signal) =>
      waitingForDefault
        ? new Promise<never>(() => undefined)
        : reportApi.monthlyTrend(
            queryFor("/api/reports/monthly-trend", { ...scope, months: "6" }),
            signal,
          ),
    `${scopeKey}${revision}${waitingForDefault}`,
  );
  const options = useResource(
    (signal) =>
      waitingForDefault
        ? new Promise<never>(() => undefined)
        : reportApi.filterOptions(
            queryFor("/api/reports/filter-options", scope),
            signal,
          ),
    `${scope.date_from}${scope.date_to}${scope.report_id}${revision}${waitingForDefault}`,
  );
  const saved = useResource(
    (signal) => reportApi.saved({ limit: 100, sort_order: "latest" }, signal),
    String(revision),
  );
  const dashboard = resource.data?.data;
  const resolvedScope = dashboard
    ? {
        ...scope,
        date_from: dashboard.period.date_from,
        date_to: dashboard.period.date_to,
      }
    : scope;
  const selectReport = (report: Schema<"SavedReportData">) => {
    setParams((previous) => applyView(previous, report), { replace: true });
    setHistoryOpen(false);
  };
  return (
    <>
      <section id="attendance" className="noncompliance-section">
        <div className="workspace-heading">
          <div className="workspace-heading-title">
            <h1>Non-compliance</h1>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="secondary" onClick={() => setImporting("roster")}>
              <Upload size={15} /> Upload roster
            </Button>
            <Button variant="secondary" onClick={() => setImporting("punches")}>
              <Upload size={15} /> Upload swipes
            </Button>
            <Button variant="secondary" onClick={() => setPacksOpen(true)}>
              <FileStack size={15} /> Manager packs
            </Button>
            <Button
              variant="secondary"
              disabled={resource.loading || !dashboard}
              onClick={() => setReportMode("export")}
            >
              <Download size={15} /> Export
            </Button>
          </div>
        </div>
        <FilterBar
          draft={draft}
          options={options.data?.data}
          onField={(name, value) => update({ ...draft, [name]: value })}
          onClear={() =>
            update({
              ...draft,
              ...Object.fromEntries(CUT_NAMES.map((name) => [name, ""])),
            })
          }
          period={
            <>
              <label>
                From
                <DatePicker
                  ariaLabel="From"
                  required
                  disabled={Boolean(draft.report_id)}
                  value={draft.date_from ?? ""}
                  max={draft.date_to}
                  range={[draft.date_from, draft.date_to]}
                  onChange={(value) => update({ ...draft, date_from: value })}
                />
              </label>
              <label>
                To
                <DatePicker
                  ariaLabel="To"
                  required
                  disabled={Boolean(draft.report_id)}
                  value={draft.date_to ?? ""}
                  min={draft.date_from}
                  range={[draft.date_from, draft.date_to]}
                  onChange={(value) => update({ ...draft, date_to: value })}
                />
              </label>
              <div className="saved-control">
                <label>
                  Saved reports
                  <SavedReportInput
                    value={draft.report_id ?? ""}
                    selectedLabel={
                      saved.data?.data.find(
                        (item) => item.report_id === draft.report_id,
                      )?.label ??
                      `Saved report, ${draft.date_from} to ${draft.date_to}`
                    }
                    revision={revision}
                    onChange={(report) => {
                      if (report) selectReport(report);
                      else
                        setScope({
                          ...scope,
                          ...defaultPeriod(),
                          report_id: "",
                        });
                    }}
                  />
                </label>
                <button
                  type="button"
                  className="saved-history-button"
                  aria-label="Save this period for review"
                  title={
                    scope.report_id
                      ? "This report is already saved"
                      : "Save this period for review"
                  }
                  disabled={
                    Boolean(scope.report_id) || resource.loading || !dashboard
                  }
                  onClick={() => setReportMode("save")}
                >
                  <BookmarkPlus size={18} />
                </button>
                <button
                  type="button"
                  className="saved-history-button"
                  aria-label="Browse saved report history"
                  title="Browse saved report history"
                  onClick={() => setHistoryOpen(true)}
                >
                  <History size={18} />
                </button>
              </div>
            </>
          }
        />
        {error && <ErrorNotice error={error} />}
        {resource.error && (
          <ErrorNotice error={resource.error} retry={resource.refresh} />
        )}
        <KpiStrip
          summary={dashboard?.summary}
          change={scope.report_id ? null : months.data?.data.at(-1)?.change}
          loading={resource.loading}
        />
        <div className="noncompliance-grid">
          <ExceptionFilters counts={dashboard?.summary.exception_counts} />
          <AttendanceTable
            scope={resolvedScope}
            noRoster={dashboard?.summary.employees === 0}
            revision={revision}
            onChanged={refresh}
          />
          <MiniCharts
            scope={resolvedScope}
            revision={revision}
            weeks={dashboard?.weekly_trend}
            loading={resource.loading}
            months={months}
            onSelectManager={(manager) =>
              update({ ...draft, manager_name: manager })
            }
          />
        </div>
      </section>
      <HrReview scope={resolvedScope} revision={revision} onChanged={refresh} />
      <SourceRecords revision={revision} />
      <Holidays onChanged={refresh} revision={revision} />
      <Activity revision={revision} />
      {importing && (
        <ImportDialog
          kind={importing}
          close={() => setImporting(null)}
          onImported={refresh}
        />
      )}
      {reportMode && (
        <ReportDialog
          mode={reportMode}
          scope={resolvedScope}
          close={() => setReportMode(null)}
          onSaved={(report) => {
            selectReport(report);
            refresh();
          }}
          onExported={refresh}
        />
      )}
      {packsOpen && (
        <ManagerPacksDialog
          reportId={scope.report_id ?? ""}
          close={() => setPacksOpen(false)}
          onSaveFirst={() => {
            setPacksOpen(false);
            setReportMode("save");
          }}
          onChanged={refresh}
        />
      )}
      <Modal
        size="lg"
        open={historyOpen}
        onOpenChange={setHistoryOpen}
        title="Saved reports"
        description="Open a snapshot to continue reviewing attendance for that period."
      >
        <ResourceList
          path="/api/reports"
          namespace="saved"
          loader={reportApi.saved}
          revision={revision}
          select={(response) => ({ ...response, rows: response.data })}
          columns={[
            { key: "label", title: "Report" },
            { key: "date_from", title: "From" },
            { key: "date_to", title: "To" },
            { key: "employees", title: "Employees" },
            { key: "reviewed", title: "Reviewed" },
            { key: "compliance", render: (row) => percent(row.compliance) },
          ]}
          rowKey={(row) => row.report_id}
          actions={(row) => (
            <Button variant="secondary" onClick={() => selectReport(row)}>
              Open report <ArrowRight size={14} />
            </Button>
          )}
        />
      </Modal>
    </>
  );
}
