import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { ArrowDown, ArrowUp } from "lucide-react";
import { reportApi } from "@/components/reports/Reportsapi";
import { TrendChart, type TrendPoint } from "@/components/dashboard/TrendChart";
import { ErrorNotice } from "@/components/ui/primitives";
import { useResource } from "@/hooks/useResource";
import { queryFor } from "@/utils/api";
import { cn } from "@/utils/cn";
import type { FilterValues, Schema } from "@/types/contracts";

interface MonthlyResource {
  data?: { data: Schema<"MonthlyTrendPointData">[] };
  error: string;
  loading: boolean;
  refresh: () => void;
}

const dayLabel = (value: string) =>
  new Date(`${value}T00:00:00`).toLocaleDateString("en-IN", {
    day: "numeric",
    month: "short",
  });
const monthLabel = (value: string) =>
  new Date(`${value}T00:00:00`).toLocaleDateString("en-IN", {
    month: "short",
    year: "2-digit",
  });

function ManagerChart({
  scope,
  revision,
  onSelect,
}: {
  scope: FilterValues;
  revision: number;
  onSelect: (manager: string) => void;
}) {
  const [highest, setHighest] = useState(true);
  const resource = useResource(
    (signal) =>
      reportApi.managers(
        queryFor("/api/reports/managers", {
          ...scope,
          sort_by: "compliance",
          sort_order: highest ? "z_to_a" : "a_to_z",
          limit: "10",
        }),
        signal,
      ),
    JSON.stringify(scope) + revision + highest,
  );
  const managers = resource.data?.data.filter(
    (manager) => manager.compliance !== null,
  );
  return (
    <section className="mini-chart" aria-labelledby="manager-chart-title">
      <div className="mini-chart-heading">
        <h3 id="manager-chart-title">Compliance by manager</h3>
        <button
          type="button"
          className="sort-button"
          onClick={() => setHighest(!highest)}
        >
          {highest ? "Highest first" : "Lowest first"}
          {highest ? (
            <ArrowDown size={11} aria-hidden />
          ) : (
            <ArrowUp size={11} aria-hidden />
          )}
        </button>
      </div>
      {resource.error ? (
        <ErrorNotice error={resource.error} retry={resource.refresh} />
      ) : resource.loading ? (
        <div className="mini-chart-loading manager-loading" />
      ) : managers?.length ? (
        <ol className="manager-bars">
          {managers.map((manager) => (
            <li key={manager.manager_name}>
              <button
                type="button"
                title={`${manager.manager_name}: ${manager.present_days} of ${manager.expected_days} days present, ${manager.employees} people. Select to filter.`}
                onClick={() => onSelect(manager.manager_name)}
              >
                <span className="manager-bar-name">{manager.manager_name}</span>
                <span className="manager-bar-track" aria-hidden>
                  <span style={{ width: `${manager.compliance}%` }} />
                </span>
                <span className="manager-bar-value">
                  {manager.compliance!.toFixed(0)}%
                </span>
              </button>
            </li>
          ))}
        </ol>
      ) : (
        <p className="mini-chart-empty">No manager has rostered days here.</p>
      )}
    </section>
  );
}

function TrendPanel({
  weeks,
  months,
  loading,
}: {
  weeks?: Schema<"TrendPointData">[];
  months: MonthlyResource;
  loading: boolean;
}) {
  // Kept in the URL so the export uses the same Week or Month view.
  const [params, setParams] = useSearchParams();
  const view = params.get("trend") === "monthly" ? "monthly" : "weekly";
  const setView = (next: "weekly" | "monthly") =>
    setParams(
      (previous) => {
        const updated = new URLSearchParams(previous);
        updated.set("trend", next);
        return updated;
      },
      { replace: true },
    );
  const points: TrendPoint[] =
    view === "weekly"
      ? (weeks ?? []).map((week) => ({
          id: week.week_start,
          label: dayLabel(week.week_start),
          expected: week.expected_days,
          present: week.present_days,
          compliance: week.compliance,
        }))
      : (months.data?.data ?? []).map((month) => ({
          id: month.month,
          label: monthLabel(month.month),
          expected: month.expected_days,
          present: month.present_days,
          compliance: month.compliance,
        }));
  return (
    <section
      className="mini-chart trend-panel"
      aria-labelledby="trend-chart-title"
    >
      <div className="mini-chart-heading">
        <h3 id="trend-chart-title">Compliance trend</h3>
        <div className="segmented" role="group" aria-label="Trend period">
          {(["weekly", "monthly"] as const).map((option) => (
            <button
              key={option}
              type="button"
              aria-pressed={view === option}
              className={cn(view === option && "active")}
              onClick={() => setView(option)}
            >
              {option === "weekly" ? "Week" : "Month"}
            </button>
          ))}
        </div>
      </div>
      {view === "monthly" && months.error ? (
        <ErrorNotice error={months.error} retry={months.refresh} />
      ) : (view === "monthly" ? months.loading : loading) ? (
        <div className="mini-chart-loading" />
      ) : points.some((point) => point.compliance !== null) ? (
        <TrendChart
          points={points}
          title={`Compliance per ${view === "weekly" ? "week" : "month"}`}
        />
      ) : (
        <p className="mini-chart-empty">No rostered days to plot yet.</p>
      )}
    </section>
  );
}

export function MiniCharts({
  scope,
  revision,
  weeks,
  months,
  loading,
  onSelectManager,
}: {
  scope: FilterValues;
  revision: number;
  weeks?: Schema<"TrendPointData">[];
  months: MonthlyResource;
  loading: boolean;
  onSelectManager: (manager: string) => void;
}) {
  return (
    <aside className="mini-charts" aria-label="Compliance charts">
      <ManagerChart
        scope={scope}
        revision={revision}
        onSelect={onSelectManager}
      />
      <TrendPanel weeks={weeks} months={months} loading={loading} />
    </aside>
  );
}
