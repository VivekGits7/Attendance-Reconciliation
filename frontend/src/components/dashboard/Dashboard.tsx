import { Link } from "react-router-dom";
import { ArrowUpRight, CalendarCheck2, CircleAlert, Users } from "lucide-react";
import { reportApi } from "@/components/reports/Reportsapi";
import { ReportActions } from "@/components/reports/ReportActions";
import { FilterPanel } from "@/components/ui/filters";
import { useFilters } from "@/components/ui/resourceList";
import {
  Badge,
  Card,
  ErrorNotice,
  Loading,
  PageTitle,
} from "@/components/ui/primitives";
import { DataTable, RecordDetails } from "@/components/ui/data";
import { useResource } from "@/hooks/useResource";
import { queryFor } from "@/utils/api";
import { lastWeek, percent } from "@/utils/format";

export default function Dashboard() {
  const [scope, setScope] = useFilters(
    "/api/reports/dashboard",
    "overview",
    lastWeek(),
  );
  const resource = useResource(
    (signal) =>
      reportApi.dashboard(queryFor("/api/reports/dashboard", scope), signal),
    JSON.stringify(scope),
  );
  const dashboard = resource.data?.data;
  const reportsLink = `/reports?tab=employees&${new URLSearchParams(Object.fromEntries(Object.entries(scope).map(([key, value]) => [`employees.${key}`, value])))}`;
  return (
    <>
      <PageTitle
        title="Attendance overview"
        description="See office attendance, find teams that need attention, and turn findings into an HR review."
        action={
          <ReportActions
            scope={
              dashboard
                ? {
                    ...scope,
                    date_from: dashboard.period.date_from,
                    date_to: dashboard.period.date_to,
                    report_id: dashboard.period.report_id ?? "",
                  }
                : scope
            }
            onSaved={resource.refresh}
          />
        }
      />
      <FilterPanel
        path="/api/reports/dashboard"
        value={scope}
        onChange={setScope}
      />
      {resource.loading ? (
        <Loading />
      ) : resource.error ? (
        <ErrorNotice error={resource.error} retry={resource.refresh} />
      ) : (
        dashboard && (
          <>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <p className="text-sm text-muted-foreground">
                {dashboard.period.date_from} – {dashboard.period.date_to}
                {dashboard.period.label && ` · ${dashboard.period.label}`}
              </p>
              <Badge tone={dashboard.period.report_id ? "good" : "neutral"}>
                {dashboard.period.report_id ? "Saved snapshot" : "Live report"}
              </Badge>
            </div>
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
              {[
                {
                  title: "Office compliance",
                  value: percent(dashboard.summary.compliance),
                  hint: `${dashboard.summary.present_days} of ${dashboard.summary.expected_days} expected days`,
                  icon: CalendarCheck2,
                },
                {
                  title: "Employees",
                  value: dashboard.summary.employees.toLocaleString(),
                  hint: `${dashboard.summary.ranked_employees} with scheduled days`,
                  icon: Users,
                },
                {
                  title: "Need attention",
                  value: dashboard.summary.needs_attention.toLocaleString(),
                  hint: `${dashboard.summary.absent_all_days} absent every scheduled day`,
                  icon: CircleAlert,
                },
                {
                  title: "HR reviewed",
                  value: dashboard.summary.reviewed.toLocaleString(),
                  hint: dashboard.period.report_id
                    ? "Reviews recorded in this snapshot"
                    : "Save a snapshot to start reviews",
                  icon: CalendarCheck2,
                },
              ].map(({ title, value, hint, icon: Icon }) => (
                <Card key={title} className="p-5">
                  <div className="flex items-center justify-between">
                    <p className="text-sm text-muted-foreground">{title}</p>
                    <Icon className="size-5 text-primary" />
                  </div>
                  <p className="mt-4 text-3xl font-semibold tracking-tight">
                    {value}
                  </p>
                  <p className="mt-2 text-xs leading-5 text-muted-foreground">
                    {hint}
                  </p>
                </Card>
              ))}
            </div>
            <Card
              title="Weekly compliance"
              action={
                <Link
                  to={reportsLink}
                  className="inline-flex min-h-11 items-center gap-2 text-sm font-medium text-primary"
                >
                  View employees
                  <ArrowUpRight className="size-4" />
                </Link>
              }
            >
              <div className="space-y-5">
                {dashboard.weekly_trend.length ? (
                  dashboard.weekly_trend.map((week) => (
                    <div
                      key={week.week_start}
                      className="grid gap-2 sm:grid-cols-[180px_1fr_150px]"
                    >
                      <p className="text-sm text-muted-foreground">
                        {week.week_start} – {week.week_end}
                      </p>
                      <div className="flex items-center gap-3">
                        <progress
                          value={week.compliance ?? 0}
                          max={100}
                          className="h-2.5 w-full accent-primary"
                          aria-label={`Compliance for week starting ${week.week_start}`}
                        />
                        <span className="min-w-24 text-right text-sm font-medium">
                          {percent(week.compliance)}
                        </span>
                      </div>
                      <p className="text-sm text-muted-foreground sm:text-right">
                        {week.present_days} / {week.expected_days} days
                      </p>
                    </div>
                  ))
                ) : (
                  <p className="text-sm text-muted-foreground">
                    No weekly attendance in this period.
                  </p>
                )}
              </div>
              <div className="mt-6 flex flex-wrap gap-x-8 gap-y-2 border-t border-border pt-4 text-sm text-muted-foreground">
                <span>
                  Present days{" "}
                  <strong className="ml-2 text-foreground">
                    {dashboard.summary.present_days}
                  </strong>
                </span>
                <span>
                  Missed days{" "}
                  <strong className="ml-2 text-foreground">
                    {dashboard.summary.absent_days}
                  </strong>
                </span>
                <span>
                  Not scheduled{" "}
                  <strong className="ml-2 text-foreground">
                    {dashboard.summary.not_scheduled}
                  </strong>
                </span>
              </div>
            </Card>
            <div className="grid gap-6 xl:grid-cols-2">
              <Card title="Highest compliance">
                <DataTable
                  rows={dashboard.top}
                  columns={[
                    { key: "rank", title: "#" },
                    { key: "employee_name", title: "Employee" },
                    {
                      key: "recorded_days",
                      title: "Recorded / expected",
                      render: (row) =>
                        `${row.recorded_days} / ${row.scheduled_days}`,
                    },
                    {
                      key: "compliance",
                      render: (row) => percent(row.compliance),
                    },
                  ]}
                  rowKey={(row) => row.employee_code}
                />
              </Card>
              <Card title="Lowest compliance">
                <DataTable
                  rows={dashboard.bottom}
                  columns={[
                    { key: "rank", title: "#" },
                    { key: "employee_name", title: "Employee" },
                    {
                      key: "recorded_days",
                      title: "Recorded / expected",
                      render: (row) =>
                        `${row.recorded_days} / ${row.scheduled_days}`,
                    },
                    {
                      key: "compliance",
                      render: (row) => percent(row.compliance),
                    },
                  ]}
                  rowKey={(row) => row.employee_code}
                />
              </Card>
            </div>
            <Card title="Data notes">
              <div className="grid gap-4 sm:grid-cols-3">
                <div>
                  <p className="text-2xl font-semibold">
                    {dashboard.notes.holidays.length}
                  </p>
                  <p className="text-sm text-muted-foreground">
                    Holidays excluded
                  </p>
                </div>
                <div>
                  <p className="text-2xl font-semibold">
                    {dashboard.notes.unmatched_codes}
                  </p>
                  <p className="text-sm text-muted-foreground">
                    Unmatched punch codes
                  </p>
                </div>
                <div>
                  <p className="text-2xl font-semibold">
                    {dashboard.notes.roster_without_punches}
                  </p>
                  <p className="text-sm text-muted-foreground">
                    Employees without punches
                  </p>
                </div>
              </div>
              {dashboard.notes.holidays.length > 0 && (
                <div className="mt-5">
                  <DataTable
                    rows={dashboard.notes.holidays}
                    columns={[{ key: "holiday_date" }, { key: "description" }]}
                  />
                </div>
              )}
              <details className="mt-5">
                <summary className="min-h-11 cursor-pointer text-sm font-medium">
                  Report period & full summary
                </summary>
                <RecordDetails
                  value={{
                    period: dashboard.period,
                    summary: dashboard.summary,
                  }}
                />
              </details>
            </Card>
          </>
        )
      )}
    </>
  );
}
