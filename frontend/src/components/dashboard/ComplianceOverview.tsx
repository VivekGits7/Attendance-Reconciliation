import {
  CalendarDays,
  CalendarCheck2,
  CalendarX2,
  TrendingUp,
  ArrowUpRight,
  Trophy,
  CircleAlert,
  Info,
} from "lucide-react";
import { percent } from "@/utils/format";
import type { Schema } from "@/types/contracts";

export function ComplianceOverview({
  data,
  loading,
}: {
  data?: Schema<"DashboardData">;
  loading: boolean;
}) {
  const summary = data?.summary;
  const metrics = [
    {
      label: "Overall compliance",
      value: summary?.compliance != null ? percent(summary.compliance) : "—",
      hint: "Recorded vs. expected office days",
      Icon: TrendingUp,
      tone: "purple",
    },
    {
      label: "Expected days",
      value: summary?.expected_days.toLocaleString() ?? "—",
      hint: "Based on your team’s schedules",
      Icon: CalendarDays,
      tone: "neutral",
    },
    {
      label: "Present days",
      value: summary?.present_days.toLocaleString() ?? "—",
      hint: "Confirmed by access-card records",
      Icon: CalendarCheck2,
      tone: "green",
    },
    {
      label: "Absent days",
      value: summary?.absent_days.toLocaleString() ?? "—",
      hint: "Expected days without a record",
      Icon: CalendarX2,
      tone: "amber",
    },
  ];
  return (
    <>
      <div className="metric-grid" aria-busy={loading}>
        {metrics.map(({ label, value, hint, Icon, tone }) => (
          <article className={`metric-card ${tone}`} key={label}>
            <div className="metric-label">
              {label}
              <span className="metric-icon">
                <Icon size={18} strokeWidth={1.8} />
              </span>
            </div>
            <strong
              className={
                loading ? "metric-number metric-loading" : "metric-number"
              }
            >
              {value}
            </strong>
            <p>{hint}</p>
          </article>
        ))}
      </div>
      <section className="panel compliance-panel">
        <div className="panel-heading">
          <div>
            <h2>Compliance at a glance</h2>
            <p>A clear view of office attendance across your team.</p>
          </div>
          <a className="inline-link" href="#attendance">
            View all employees <ArrowUpRight size={15} />
          </a>
        </div>
        <div className="compliance-content">
          <div className="compliance-bar-heading">
            <span>
              <strong>
                {summary?.compliance != null
                  ? percent(summary.compliance)
                  : "—"}
              </strong>{" "}
              of expected days recorded
            </span>
            <div className="legend">
              <span>
                <i className="green-dot" />
                {summary?.present_days ?? "—"} present
              </span>
              <span>
                <i className="amber-dot" />
                {summary?.absent_days ?? "—"} absent
              </span>
            </div>
          </div>
          <div
            className="compliance-bar"
            style={
              summary?.expected_days
                ? undefined
                : { background: "var(--muted)" }
            }
            role="img"
            aria-label={
              summary
                ? `${summary.present_days} present and ${summary.absent_days} absent out of ${summary.expected_days} expected days`
                : "Generate a report to see compliance"
            }
          >
            <span
              style={{
                width: `${summary?.expected_days ? (summary.present_days / summary.expected_days) * 100 : 0}%`,
              }}
            />
          </div>
          <div className="rankings-grid">
            {[
              {
                title: "Highest compliance",
                items: data?.top,
                Icon: Trophy,
                tone: "top",
              },
              {
                title: "Needs a closer look",
                items: data?.bottom,
                Icon: CircleAlert,
                tone: "bottom",
              },
            ].map(({ title, items, Icon, tone }) => (
              <div className={`ranking-block ${tone}`} key={tone}>
                <h3>
                  <Icon size={16} />
                  {title}
                  <span>TOP 5</span>
                </h3>
                {items?.length ? (
                  <ol>
                    {items.map((employee) => (
                      <li key={employee.employee_code}>
                        <span className="rank-number">
                          {String(employee.rank).padStart(2, "0")}
                        </span>
                        <div>
                          <strong>{employee.employee_name}</strong>
                          <small>
                            {employee.employee_code} · {employee.recorded_days}{" "}
                            / {employee.scheduled_days} days
                          </small>
                        </div>
                        <span className="rank-percent">
                          {percent(employee.compliance)}
                        </span>
                      </li>
                    ))}
                  </ol>
                ) : (
                  <div className="ranking-empty">
                    {loading
                      ? "Loading your team’s compliance…"
                      : "Rankings appear when employees have expected office days."}
                  </div>
                )}
              </div>
            ))}
          </div>
          <p className="compliance-note">
            <Info size={13} /> Weekends and holidays are excluded. Employees
            without expected days are not ranked. Equal percentages share a
            rank.
          </p>
          {data &&
            (data.notes.unmatched_codes > 0 ||
              data.notes.roster_without_punches > 0) && (
              <div className="data-note">
                <CircleAlert size={15} />
                <span>
                  {data.notes.unmatched_codes} unmatched card codes ·{" "}
                  {data.notes.roster_without_punches} roster employees without
                  punches in this period.
                </span>
                <a href="#records">
                  Check source records <ArrowUpRight size={13} />
                </a>
              </div>
            )}
          {data?.weekly_trend && data.weekly_trend.length > 1 && (
            <details className="weekly-trend">
              <summary>Weekly attendance trend</summary>
              <div className="grid gap-3 pt-3">
                {data.weekly_trend.map((week) => (
                  <div
                    className="flex items-center gap-4 text-sm"
                    key={week.week_start}
                  >
                    <span className="w-48 shrink-0">
                      {week.week_start} – {week.week_end}
                    </span>
                    <progress
                      className="h-2 flex-1"
                      max={100}
                      value={week.compliance ?? 0}
                      aria-label={`Week of ${week.week_start}`}
                    />
                    <strong>{percent(week.compliance)}</strong>
                  </div>
                ))}
              </div>
            </details>
          )}
        </div>
      </section>
    </>
  );
}
