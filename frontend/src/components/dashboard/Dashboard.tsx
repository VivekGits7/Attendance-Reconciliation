import { useState } from "react";
import {
  ArrowRight,
  CalendarDays,
  History,
  Users,
  Fingerprint,
  CircleAlert,
} from "lucide-react";
import { reportApi } from "@/components/reports/Reportsapi";
import { punchApi } from "@/components/punches/Punchesapi";
import { ReportActions } from "@/components/reports/ReportActions";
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
  const refresh = () => setRevision((value) => value + 1);
  const scopeKey = JSON.stringify(scope);
  const { draft, error, update } = useAutoFilters(scope, setScope, (next) => {
    queryFor("/api/reports/dashboard", next);
  });
  const resource = useResource(
    (signal) =>
      reportApi.dashboard(queryFor("/api/reports/dashboard", scope), signal),
    scopeKey + revision,
  );
  const saved = useResource(
    (signal) => reportApi.saved({ limit: 100, sort_order: "latest" }, signal),
    String(revision),
  );
  const imports = useResource(
    (signal) => punchApi.imports({ limit: 1, sort_order: "latest" }, signal),
    String(revision),
  );
  const coverage = useResource(
    (signal) =>
      scope.report_id
        ? Promise.resolve(undefined)
        : punchApi.coverage(
            { date_from: scope.date_from, date_to: scope.date_to, limit: 1 },
            signal,
          ),
    scopeKey + revision,
  );
  const dashboard = resource.data?.data;
  const latestImport = imports.data?.data[0];
  const noPunches =
    dashboard &&
    !scope.report_id &&
    !coverage.loading &&
    coverage.data?.total === 0;
  const partialCoverage =
    dashboard &&
    !scope.report_id &&
    !coverage.loading &&
    coverage.data?.date_from &&
    coverage.data?.date_to &&
    (dashboard.period.date_from < coverage.data.date_from ||
      dashboard.period.date_to > coverage.data.date_to);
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
            <ReportActions
              scope={resolvedScope}
              disabled={resource.loading || !dashboard}
              onSaved={(report) => {
                selectReport(report);
                refresh();
              }}
              onExported={refresh}
            />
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
                    else setScope({ ...scope, ...lastWeek(), report_id: "" });
                  }}
                />
              </Field>
              <button
                type="button"
                className="saved-history-button"
                aria-label="Browse saved report history"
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
        {coverage.error && !scope.report_id && (
          <ErrorNotice
            error={`Could not check access-card records: ${coverage.error}`}
            retry={coverage.refresh}
          />
        )}
        {(noPunches || partialCoverage) && dashboard && (
          <div
            role="status"
            className="flex flex-col gap-4 rounded-lg border border-border bg-[var(--amber-soft)] p-5 sm:flex-row sm:items-center"
          >
            <CircleAlert size={20} className="shrink-0 text-[var(--amber)]" />
            <div className="flex-1 space-y-1">
              <p className="font-semibold">
                {noPunches
                  ? "No access-card records for this period"
                  : "Selected dates extend beyond saved access-card records"}
              </p>
              <p className="text-sm text-muted-foreground">
                {noPunches ? (
                  <>
                    No punches are saved from {dashboard.period.date_from} to{" "}
                    {dashboard.period.date_to}.
                  </>
                ) : (
                  <>
                    Saved punches in this report run from{" "}
                    {coverage.data?.date_from} to {coverage.data?.date_to}.
                  </>
                )}{" "}
                Scheduled days without punches count as absent and reduce
                compliance.
                {latestImport && (
                  <>
                    {" "}
                    Your latest import covers {latestImport.date_from} to{" "}
                    {latestImport.date_to}.
                  </>
                )}
              </p>
            </div>
            {latestImport &&
            (latestImport.date_from !== dashboard.period.date_from ||
              latestImport.date_to !== dashboard.period.date_to) ? (
              <Button
                variant="secondary"
                onClick={() => {
                  setScope({
                    ...scope,
                    date_from: latestImport.date_from,
                    date_to: latestImport.date_to,
                    report_id: "",
                  });
                }}
              >
                View latest import <ArrowRight size={16} />
              </Button>
            ) : (
              !imports.loading &&
              !imports.error && (
                <Button
                  variant="secondary"
                  onClick={() => setImporting({ kind: "punches" })}
                >
                  Import access-card records
                </Button>
              )
            )}
            {imports.error && (
              <ErrorNotice error={imports.error} retry={imports.refresh} />
            )}
          </div>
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
