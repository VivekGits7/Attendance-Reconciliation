import {
  ArrowUpRight,
  CalendarRange,
  CircleAlert,
  Gauge,
  Info,
  Trophy,
  UserCheck,
  UserX,
} from "lucide-react";
import { percent } from "@/utils/format";
import { WeeklyTrendChart } from "@/components/dashboard/WeeklyTrendChart";
import type { Schema } from "@/types/contracts";

export function ComplianceOverview({
  data,
  loading,
}: {
  data?: Schema<"DashboardData">;
  loading: boolean;
}) {
  const summary = data?.summary;
  const expected = summary?.expected_days;
  const present = summary?.present_days;
  const absent = summary?.absent_days;
  const metrics = [
    {
      label: "Overall compliance",
      hint: "Recorded vs. expected office days",
      value: summary?.compliance != null ? percent(summary.compliance) : "—",
      Icon: Gauge,
      tone: "purple",
      help: "Share of expected office days that have an access-card punch.",
      math:
        summary?.compliance != null
          ? `${present} of ${expected} expected days = ${percent(summary.compliance)}`
          : undefined,
    },
    {
      label: "Expected days",
      hint: "Based on your team’s schedules",
      value: expected?.toLocaleString() ?? "—",
      Icon: CalendarRange,
      tone: "neutral",
      help: "Office days the roster says your team should be in during these dates. Weekends, holidays and days off are left out.",
      math: undefined,
    },
    {
      label: "Present days",
      hint: "Confirmed by access-card records",
      value: present?.toLocaleString() ?? "—",
      Icon: UserCheck,
      tone: "green",
      help: "Expected office days with at least one access-card punch. Punches on days off don’t count here.",
      math: undefined,
    },
    {
      label: "Absent days",
      hint: "Expected days without a record",
      value: absent?.toLocaleString() ?? "—",
      Icon: UserX,
      tone: "amber",
      help: "Expected office days with no punch at all.",
      math:
        expected != null && present != null
          ? `${expected} expected − ${present} present = ${absent}`
          : undefined,
    },
  ];
  return (
    <>
      <div className="metric-grid" aria-busy={loading}>
        {metrics.map(({ label, value, hint, Icon, tone, help, math }) => (
          <article
            className={`metric-card ${tone}`}
            key={label}
            tabIndex={0}
            aria-describedby={`metric-help-${tone}`}
          >
            <div className="metric-label">
              <span className="inline-flex items-center gap-1.5">
                {label}
                <Info size={13} className="metric-info" aria-hidden />
              </span>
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
            <span
              id={`metric-help-${tone}`}
              role="tooltip"
              className="metric-tooltip"
            >
              <strong>{label}</strong>
              {help}
              {math && <em>{math}</em>}
            </span>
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
                title: "Top 5 compliance",
                items: data?.top,
                Icon: Trophy,
                tone: "top",
              },
              {
                title: "Bottom 5 compliance",
                items: data?.bottom,
                Icon: CircleAlert,
                tone: "bottom",
              },
            ].map(({ title, items, Icon, tone }) => (
              <div className={`ranking-block ${tone}`} key={tone}>
                <h3>
                  <Icon size={16} />
                  {title}
                </h3>
                {items?.length ? (
                  <ol>
                    {items.map((employee, index) => (
                      <li key={employee.employee_code}>
                        <span className="rank-number">
                          {String(index + 1).padStart(2, "0")}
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
          {data?.weekly_trend && data.weekly_trend.length > 1 && (
            <div className="weekly-trend">
              <div className="weekly-trend-heading">
                <h3>Weekly attendance trend</h3>
                <span>Share of expected office days with a recorded punch</span>
              </div>
              <WeeklyTrendChart weeks={data.weekly_trend} />
            </div>
          )}
        </div>
      </section>
    </>
  );
}
