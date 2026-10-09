import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  ArrowRight,
  BookmarkPlus,
  CalendarDays,
  Download,
  History,
  Upload,
  Users,
  Fingerprint,
} from "lucide-react";
import { reportApi } from "@/components/reports/Reportsapi";
import { punchApi } from "@/components/punches/Punchesapi";
import {
  ReportDialog,
  type ReportMode,
} from "@/components/reports/ReportDialog";
import { SavedReportInput } from "@/components/reports/SavedReportInput";
import { ComplianceOverview } from "@/components/dashboard/ComplianceOverview";
import { AttendanceTable } from "@/components/dashboard/AttendanceTable";
import Roster from "@/components/roster/Roster";
import Punches from "@/components/punches/Punches";
import Holidays from "@/components/holidays/Holidays";
import Activity from "@/components/activity/Activity";
import { ImportDialog } from "@/components/records/ImportDialog";
import { FileDrop } from "@/components/records/FileDrop";
import {
  IMPORT_SOURCES,
  type ImportKind,
} from "@/components/records/importSources";
import { ResourceList, useFilters } from "@/components/ui/resourceList";
import { ManagerInput } from "@/components/ui/filters";
import { Modal } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { ErrorNotice, Field } from "@/components/ui/primitives";
import { DatePicker } from "@/components/ui/DatePicker";
import { useAutoFilters } from "@/hooks/useAutoFilters";
import { useResource } from "@/hooks/useResource";
import { queryFor } from "@/utils/api";
import { lastWeek, percent } from "@/utils/format";
import { cn } from "@/utils/cn";
import type { Schema } from "@/types/contracts";

export default function Dashboard() {
  const [scope, setScope] = useFilters("/api/reports/dashboard", "period", {
    ...lastWeek(),
    manager_name: "",
    report_id: "",
  });
  const [revision, setRevision] = useState(0);
  const [importing, setImporting] = useState<{
    kind: ImportKind;
    file?: File;
    effective?: string;
  } | null>(null);
  const [rosterEffective, setRosterEffective] = useState("");
  const [recordsTab, setRecordsTab] = useState("roster");
  const [historyOpen, setHistoryOpen] = useState(false);
  const [reportMode, setReportMode] = useState<ReportMode | null>(null);
  const refresh = () => setRevision((value) => value + 1);
  const scopeKey = JSON.stringify(scope);
  const { draft, error, update } = useAutoFilters(scope, setScope, (next) => {
    queryFor("/api/reports/dashboard", next);
  });
  const [params] = useSearchParams();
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
      : lastWeek();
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
    setScope({
      ...scope,
      report_id: report.report_id,
      date_from: report.date_from,
      date_to: report.date_to,
    });
    setHistoryOpen(false);
  };
  return (
    <>
      <section id="overview" className="overview-section">
        <div className="page-heading">
          <div>
            <span className="eyebrow">PEOPLE OPERATIONS / ATTENDANCE</span>
            <h1>
              Every office day.
              <br className="sm:hidden" /> A clearer picture.
            </h1>
            <p>
              Office-day compliance, missing records, and HR decisions. All in
              one place.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant="secondary"
              onClick={() => setImporting({ kind: "punches" })}
            >
              <Upload size={15} /> Import punches
            </Button>
            <Button
              disabled={resource.loading || !dashboard}
              onClick={() => setReportMode("export")}
            >
              <Download size={15} /> Export report
            </Button>
          </div>
        </div>
        <section className="panel period-panel">
          <div className="period-heading">
            <div className="flex items-center gap-2">
              <CalendarDays size={17} className="text-primary" />
              <h2>Reporting period</h2>
            </div>
            <div className="flex items-center gap-3">
              <span className="report-state">
                <span className="status-dot" />
                {scope.report_id ? "Saved report" : "Live attendance"}
              </span>
            </div>
          </div>
          <div className="period-form" aria-busy={resource.loading}>
            <Field label="From">
              <DatePicker
                ariaLabel="From"
                required
                disabled={Boolean(draft.report_id)}
                value={draft.date_from ?? ""}
                max={draft.date_to}
                range={[draft.date_from, draft.date_to]}
                onChange={(value) => update({ ...draft, date_from: value })}
              />
            </Field>
            <Field label="To">
              <DatePicker
                ariaLabel="To"
                required
                disabled={Boolean(draft.report_id)}
                value={draft.date_to ?? ""}
                min={draft.date_from}
                range={[draft.date_from, draft.date_to]}
                onChange={(value) => update({ ...draft, date_to: value })}
              />
            </Field>
            <Field label="Reporting manager">
              <ManagerInput
                compact
                value={draft.manager_name ?? ""}
                scope={draft}
                onChange={(value) => update({ ...draft, manager_name: value })}
              />
            </Field>
            <div className="saved-control">
              <Field label="Saved reports">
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
                      setScope({ ...scope, ...defaultPeriod(), report_id: "" });
                  }}
                />
              </Field>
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
          </div>
          {error && (
            <div className="mt-4">
              <ErrorNotice error={error} />
            </div>
          )}
        </section>
        {resource.error && (
          <ErrorNotice error={resource.error} retry={resource.refresh} />
        )}
        <ComplianceOverview data={dashboard} loading={resource.loading} />
      </section>
      <AttendanceTable
        scope={resolvedScope}
        revision={revision}
        onReviewed={refresh}
      />
      <section id="records" className="source-section">
        <div className="section-heading">
          <div>
            <span className="eyebrow">THE DATA BEHIND THE DAYS</span>
            <div className="heading-inline">
              <h2>Source records</h2>
              <p>Your employee schedules and access-card records, together.</p>
            </div>
          </div>
        </div>
        <div className="upload-grid">
          {(["roster", "punches"] as const).map((kind) => (
            <FileDrop
              key={kind}
              title={IMPORT_SOURCES[kind].title}
              description={IMPORT_SOURCES[kind].description}
              onDownloadTemplate={() => reportApi.template(kind)}
              icon={
                kind === "roster" ? (
                  <Users size={18} />
                ) : (
                  <Fingerprint size={18} />
                )
              }
              onFile={(file) =>
                setImporting({
                  kind,
                  file,
                  effective: kind === "roster" ? rosterEffective : undefined,
                })
              }
            >
              {kind === "roster" && (
                <label className="file-drop-field">
                  Effective from
                  <DatePicker
                    ariaLabel="Roster effective from"
                    placeholder="First day this roster applies"
                    value={rosterEffective}
                    onChange={setRosterEffective}
                  />
                </label>
              )}
            </FileDrop>
          ))}
        </div>
        <div className="panel source-panel">
          <div
            className="source-tabs"
            role="group"
            aria-label="Source record type"
          >
            <Button
              variant="ghost"
              aria-pressed={recordsTab === "roster"}
              className={cn("source-tab", recordsTab === "roster" && "active")}
              onClick={() => setRecordsTab("roster")}
            >
              <Users size={17} /> Employee roster
            </Button>
            <Button
              variant="ghost"
              aria-pressed={recordsTab === "punches"}
              className={cn("source-tab", recordsTab === "punches" && "active")}
              onClick={() => setRecordsTab("punches")}
            >
              <Fingerprint size={17} /> Access-card records
            </Button>
          </div>
          <div className="source-content">
            {recordsTab === "roster" ? (
              <Roster revision={revision} />
            ) : (
              <Punches revision={revision} />
            )}
          </div>
        </div>
      </section>
      <Holidays onChanged={refresh} revision={revision} />
      <Activity revision={revision} />
      {importing && (
        <ImportDialog
          kind={importing.kind}
          initialFile={importing.file}
          initialEffective={importing.effective}
          close={() => setImporting(null)}
          onImported={() => {
            if (importing.kind === "roster") setRosterEffective("");
            refresh();
          }}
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
      <Modal
        open={historyOpen}
        onOpenChange={setHistoryOpen}
        title="Saved reports"
        description="Open a snapshot to continue reviewing attendance for that period."
      >
        <ResourceList
          path="/api/reports"
          namespace="saved"
          title="Report history"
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
