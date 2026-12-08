import { useEffect, useState } from "react";
import {
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  CheckCircle2,
  Search,
} from "lucide-react";
import { reportApi } from "@/components/reports/Reportsapi";
import { EmployeeDrawer } from "@/components/reports/EmployeeDrawer";
import { EXCEPTIONS } from "@/components/dashboard/ExceptionTags";
import { ErrorNotice, Input, Loading } from "@/components/ui/primitives";
import { Dropdown } from "@/components/ui/Dropdown";
import { InfoTip } from "@/components/ui/InfoTip";
import { Pagination } from "@/components/ui/data";
import { useResource } from "@/hooks/useResource";
import { useFilters } from "@/components/ui/resourceList";
import { queryFor } from "@/utils/api";
import { cn } from "@/utils/cn";
import type { FilterValues, Schema } from "@/types/contracts";

export const EMPLOYEE_DEFAULTS: FilterValues = {
  has_exceptions: "",
  limit: "25",
  sort_by: "compliance",
  sort_order: "a_to_z",
};
const ACTION_OPTIONS = [
  { value: "", label: "Any action state" },
  { value: "open", label: "Open items" },
  { value: "done", label: "Action recorded" },
];
const REVIEW_OPTIONS = [
  { value: "", label: "Any HR review" },
  { value: "true", label: "Reviewed" },
  { value: "false", label: "Not reviewed" },
];
const LIMIT_OPTIONS = ["25", "50", "100"].map((value) => ({
  value,
  label: `${value} rows`,
}));

function SortHeader({
  column,
  label,
  filters,
  onSort,
  className,
}: {
  column: string;
  label: string;
  filters: FilterValues;
  onSort: (column: string, order: string) => void;
  className?: string;
}) {
  const active = filters.sort_by === column;
  const descending = active && filters.sort_order === "z_to_a";
  const Icon = !active ? ArrowUpDown : descending ? ArrowDown : ArrowUp;
  return (
    <th
      scope="col"
      className={className}
      aria-sort={active ? (descending ? "descending" : "ascending") : "none"}
    >
      <button
        type="button"
        className={cn("sort-button", active && "active")}
        onClick={() =>
          onSort(column, active && !descending ? "z_to_a" : "a_to_z")
        }
      >
        {label} <Icon size={11} aria-hidden />
      </button>
    </th>
  );
}

export function AttendanceTable({
  scope,
  noRoster,
  revision,
  onChanged,
}: {
  scope: FilterValues;
  noRoster: boolean;
  revision: number;
  onChanged: () => void;
}) {
  const [filters, setFilters] = useFilters(
    "/api/reports/employees",
    "employees",
    EMPLOYEE_DEFAULTS,
  );
  const [search, setSearch] = useState(filters.search ?? "");
  const [selected, setSelected] = useState<Schema<"ReportEmployeeItem"> | null>(
    null,
  );
  const scopeKey = JSON.stringify(scope);
  const [previousScope, setPreviousScope] = useState(scopeKey);
  if (previousScope !== scopeKey) {
    setPreviousScope(scopeKey);
    setSelected(null);
  }
  useEffect(() => {
    setSearch(filters.search ?? "");
  }, [filters.search]);
  useEffect(() => {
    if (search === (filters.search ?? "")) return;
    const timer = window.setTimeout(
      () => setFilters({ ...filters, search, offset: "0" }),
      300,
    );
    return () => window.clearTimeout(timer);
  }, [search, JSON.stringify(filters)]);
  useEffect(() => {
    if (filters.offset && filters.offset !== "0")
      setFilters({ ...filters, offset: "0" });
  }, [scopeKey]);
  const query = {
    ...filters,
    // No screen sets this any more; ignore one left in an old link or saved view.
    exception_type: "",
    ...scope,
    offset: previousScope === scopeKey ? (filters.offset ?? "0") : "0",
  };
  const resource = useResource(
    (signal) =>
      reportApi.employees(queryFor("/api/reports/employees", query), signal),
    JSON.stringify(query) + revision,
  );
  const result = resource.data;
  const sort = (column: string, order: string) =>
    setFilters({
      ...filters,
      sort_by: column,
      sort_order: order,
      offset: "0",
    });
  const update = (name: string, value: string) =>
    setFilters({ ...filters, [name]: value, offset: "0" });
  const everyone = !filters.has_exceptions;
  return (
    <section
      className="panel exception-panel"
      aria-label="Attendance exceptions"
    >
      <div className="exception-toolbar">
        <label className="search-control">
          <Search size={16} />
          <span className="sr-only">Search employee name or code</span>
          <Input
            className="pl-9"
            placeholder="Search name or code…"
            maxLength={200}
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
        </label>
        <div className="segmented" role="group" aria-label="Who to show">
          <button
            type="button"
            aria-pressed={!everyone}
            className={cn(!everyone && "active")}
            onClick={() => update("has_exceptions", "true")}
          >
            Non-compliance
          </button>
          <button
            type="button"
            aria-pressed={everyone}
            className={cn(everyone && "active")}
            onClick={() => update("has_exceptions", "")}
          >
            Everyone
          </button>
        </div>
        <Dropdown
          ariaLabel="Action state"
          value={filters.action_status ?? ""}
          onChange={(value) => update("action_status", value)}
          options={ACTION_OPTIONS}
        />
        {scope.report_id && (
          <Dropdown
            ariaLabel="HR review"
            value={filters.reviewed ?? ""}
            onChange={(value) => update("reviewed", value)}
            options={REVIEW_OPTIONS}
          />
        )}
        <Dropdown
          ariaLabel="Rows per page"
          value={filters.limit}
          onChange={(value) => update("limit", value)}
          options={LIMIT_OPTIONS}
        />
      </div>
      {resource.error ? (
        <div className="p-5">
          <ErrorNotice error={resource.error} retry={resource.refresh} />
        </div>
      ) : resource.loading ? (
        <Loading rows={Number(filters.limit) || 25} fill />
      ) : (
        result && (
          <>
            {result.data.length > 0 && (
              <div
                className="exception-scroll"
                tabIndex={0}
                aria-label="Employee rows"
              >
                <table className="exception-table">
                  <thead>
                    <tr>
                      <SortHeader
                        column="employee_name"
                        label="Employee"
                        filters={filters}
                        onSort={sort}
                      />
                      <SortHeader
                        column="manager_name"
                        label="Manager"
                        filters={filters}
                        onSort={sort}
                      />
                      <th scope="col" className="numeric">
                        Rostered
                      </th>
                      <SortHeader
                        column="missed_days"
                        label="Absent"
                        className="numeric"
                        filters={filters}
                        onSort={sort}
                      />
                      <th scope="col" className="numeric">
                        Excused
                      </th>
                      <SortHeader
                        column="compliance"
                        label="Compliance"
                        filters={filters}
                        onSort={sort}
                      />
                      <SortHeader
                        column="exceptions"
                        label="Exceptions"
                        className="numeric"
                        filters={filters}
                        onSort={sort}
                      />
                      <th scope="col">Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {result.data.map((employee) => (
                      <tr
                        key={employee.employee_code}
                        onClick={() => setSelected(employee)}
                      >
                        <td className="cell-employee">
                          <button
                            type="button"
                            className="employee-link"
                            onClick={(event) => {
                              event.stopPropagation();
                              setSelected(employee);
                            }}
                          >
                            <strong>{employee.employee_name}</strong>
                            <small>{employee.employee_code}</small>
                          </button>
                        </td>
                        <td className="cell-manager">
                          {employee.on_roster ? employee.manager_name : "—"}
                        </td>
                        <td className="numeric cell-rostered">
                          {employee.scheduled_days}
                        </td>
                        <td className="numeric cell-absent">
                          {employee.missed_days}
                        </td>
                        <td className="numeric cell-excused">
                          {employee.excused_days || "—"}
                        </td>
                        <td className="cell-compliance">
                          {employee.compliance === null ? (
                            <span className="muted-value">—</span>
                          ) : (
                            <span className="compliance-cell">
                              <span className="compliance-number">
                                {employee.compliance.toFixed(1)}%
                              </span>
                              <span className="compliance-track" aria-hidden>
                                <span
                                  style={{ width: `${employee.compliance}%` }}
                                />
                              </span>
                            </span>
                          )}
                        </td>
                        <td
                          className="numeric cell-exceptions"
                          title={EXCEPTIONS.filter((item) =>
                            employee.exceptions.includes(item.value),
                          )
                            .map((item) => item.label)
                            .join(", ")}
                        >
                          {employee.exceptions.length || "—"}
                        </td>
                        <td className="cell-status">
                          {employee.action_taken ? (
                            <span
                              className="status-done"
                              title={employee.action_taken}
                            >
                              <CheckCircle2 size={13} /> Action recorded
                            </span>
                          ) : employee.needs_action ? (
                            <span className="status-open">Open</span>
                          ) : employee.review?.reviewed ? (
                            <span className="status-done">
                              <CheckCircle2 size={13} /> Reviewed
                            </span>
                          ) : (
                            <span className="muted-value">—</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {!result.data.length && (
              <div className="workspace-empty">
                <h3>
                  {noRoster
                    ? "No roster covers these dates"
                    : "Nobody matches this view"}
                </h3>
                <p>
                  {noRoster
                    ? "Upload the roster first, then the swipes."
                    : "Clear a filter, switch to Everyone, or pick different dates."}
                </p>
              </div>
            )}
            <div className="table-pagination">
              <Pagination
                total={result.total}
                limit={result.limit}
                offset={result.offset}
                count={result.data.length}
                onChange={(offset) =>
                  setFilters({ ...filters, offset: String(offset) })
                }
              />
            </div>
          </>
        )
      )}
      {selected && (
        <EmployeeDrawer
          employee={selected}
          scope={scope}
          close={() => setSelected(null)}
          onChanged={onChanged}
        />
      )}
    </section>
  );
}

export function ExceptionTotal({
  counts,
}: {
  counts?: Schema<"ExceptionCountsData">;
}) {
  const total = EXCEPTIONS.reduce(
    (sum, item) => sum + (counts?.[item.value] ?? 0),
    0,
  );
  return (
    <section
      className="exception-filters exception-total"
      aria-labelledby="exception-total-title"
    >
      <h3 id="exception-total-title">Total exceptions</h3>
      <strong>{counts ? total.toLocaleString() : "—"}</strong>
      <InfoTip
        label="Total exceptions"
        means="All exceptions for the people in the current filters added together: Absent, Repeat and Unrostered. One person can have several, so this counts exceptions, not people."
        use="Each person's own number is in the Exceptions column of the table."
      />
    </section>
  );
}
