import { useEffect, useState } from "react";
import {
  ArrowRight,
  CalendarDays,
  FileSpreadsheet,
  History,
  Layers3,
  Plus,
  Users,
  Fingerprint,
} from "lucide-react";
import { reportApi } from "@/components/reports/Reportsapi";
import { ReportActions } from "@/components/reports/ReportActions";
import { ComplianceOverview } from "@/components/dashboard/ComplianceOverview";
import { AttendanceTable } from "@/components/dashboard/AttendanceTable";
import Roster from "@/components/roster/Roster";
import Punches from "@/components/punches/Punches";
import Holidays from "@/components/holidays/Holidays";
import Activity from "@/components/activity/Activity";
import { ImportDialog } from "@/components/records/ImportDialog";
import { ResourceList, useFilters } from "@/components/ui/resourceList";
import { ManagerInput } from "@/components/ui/filters";
import { Modal } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { ErrorNotice, Field, Input, Select } from "@/components/ui/primitives";
import { useResource } from "@/hooks/useResource";
import { queryFor } from "@/utils/api";
import { lastWeek, percent } from "@/utils/format";
import { errorMessage } from "@/redux/axios";
import { cn } from "@/utils/cn";
import type { Schema } from "@/types/contracts";

export default function Dashboard() {
  const [scope, setScope] = useFilters("/api/reports/dashboard", "period", {
    ...lastWeek(),
    manager_name: "",
    report_id: "",
  });
  const [draft, setDraft] = useState(scope);
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);
  const [importKind, setImportKind] = useState<"roster" | "punches" | null>(
    null,
  );
  const [recordsTab, setRecordsTab] = useState("roster");
  const [historyOpen, setHistoryOpen] = useState(false);
  const refresh = () => setRevision((value) => value + 1);
  const scopeKey = JSON.stringify(scope);
  useEffect(() => {
    setDraft(scope);
    setError("");
  }, [scopeKey]);
  const resource = useResource(
    (signal) =>
      reportApi.dashboard(queryFor("/api/reports/dashboard", scope), signal),
    scopeKey + revision,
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
              <Button
                className="last-week-button"
                variant="ghost"
                onClick={() => {
                  const next = { ...draft, ...lastWeek(), report_id: "" };
                  setDraft(next);
                  setScope(next);
                  refresh();
                }}
              >
                Last week
              </Button>
            </div>
          </div>
          <form
            onSubmit={(event) => {
              event.preventDefault();
              try {
                queryFor("/api/reports/dashboard", draft);
                setError("");
                setScope(draft);
                refresh();
              } catch (reason) {
                setError(errorMessage(reason));
              }
            }}
            className="period-form"
          >
            <Field label="From">
              <Input
                type="date"
                required
                disabled={Boolean(draft.report_id)}
                value={draft.date_from}
                onChange={(e) =>
                  setDraft({ ...draft, date_from: e.target.value })
                }
              />
            </Field>
            <Field label="To">
              <Input
                type="date"
                required
                min={draft.date_from}
                disabled={Boolean(draft.report_id)}
                value={draft.date_to}
                onChange={(e) =>
                  setDraft({ ...draft, date_to: e.target.value })
                }
              />
            </Field>
            <Field label="Reporting manager">
              <ManagerInput
                compact
                value={draft.manager_name ?? ""}
                scope={draft}
                onChange={(value) =>
                  setDraft({ ...draft, manager_name: value })
                }
              />
            </Field>
            <Button
              className="generate-button"
              type="submit"
              busy={resource.loading}
            >
              Generate report <ArrowRight size={16} />
            </Button>
            <div className="saved-control">
              <Field label="Saved reports">
                <Select
                  disabled={saved.loading || Boolean(saved.error)}
                  value={draft.report_id ?? ""}
                  onChange={(e) => {
                    const report = saved.data?.data.find(
                      (item) => item.report_id === e.target.value,
                    );
                    if (report) {
                      selectReport(report);
                    } else {
                      setScope({ ...scope, ...lastWeek(), report_id: "" });
                    }
                  }}
                >
                  <option value="">
                    {saved.loading
                      ? "Loading saved reports…"
                      : saved.error
                        ? "Saved reports unavailable"
                        : "Select a saved report"}
                  </option>
                  {saved.data?.data.map((report) => (
                    <option key={report.report_id} value={report.report_id}>
                      {report.label} · {report.date_from}
                    </option>
                  ))}
                </Select>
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
          </form>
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
            <h2>Source records</h2>
            <p>Your employee schedules and access-card records, together.</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button variant="secondary" onClick={() => setImportKind("roster")}>
              <Plus size={15} /> Update roster
            </Button>
            <Button
              variant="secondary"
              onClick={() => setImportKind("punches")}
            >
              <FileSpreadsheet size={15} /> Import card records
            </Button>
          </div>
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
            <Button
              variant="ghost"
              aria-pressed={recordsTab === "managers"}
              className={cn(
                "source-tab",
                recordsTab === "managers" && "active",
              )}
              onClick={() => setRecordsTab("managers")}
            >
              <Layers3 size={17} /> Team compliance
            </Button>
          </div>
          <div className="source-content">
            {recordsTab === "roster" ? (
              <Roster revision={revision} />
            ) : recordsTab === "punches" ? (
              <Punches revision={revision} />
            ) : (
              <ResourceList
                path="/api/reports/managers"
                namespace="teams"
                title="Reporting manager compliance"
                loader={reportApi.managers}
                revision={revision}
                initial={resolvedScope}
                select={(response) => ({ ...response, rows: response.data })}
                columns={[
                  { key: "rank", title: "Rank" },
                  { key: "manager_name", title: "Reporting manager" },
                  { key: "employees", title: "Employees" },
                  { key: "expected_days", title: "Expected days" },
                  { key: "present_days", title: "Present days" },
                  {
                    key: "compliance",
                    render: (row) => percent(row.compliance),
                  },
                  { key: "needs_attention", title: "Need attention" },
                ]}
                rowKey={(row) => row.manager_name}
              />
            )}
          </div>
        </div>
      </section>
      <Holidays onChanged={refresh} revision={revision} />
      <Activity revision={revision} />
      {importKind && (
        <ImportDialog
          kind={importKind}
          close={() => setImportKind(null)}
          onImported={refresh}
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
