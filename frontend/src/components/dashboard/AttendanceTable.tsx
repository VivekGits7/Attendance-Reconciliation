import { useEffect, useState } from "react";
import {
  Search,
  SlidersHorizontal,
  ArrowUpRight,
  CheckCircle2,
  Users,
} from "lucide-react";
import { reportApi } from "@/components/reports/Reportsapi";
import { EmployeeDialog } from "@/components/reports/EmployeeDialog";
import { Button } from "@/components/ui/button";
import {
  Badge,
  ErrorNotice,
  Input,
  Loading,
  Select,
} from "@/components/ui/primitives";
import { Pagination } from "@/components/ui/data";
import { useResource } from "@/hooks/useResource";
import { useFilters } from "@/components/ui/resourceList";
import { queryFor } from "@/utils/api";
import { percent } from "@/utils/format";
import { cn } from "@/utils/cn";
import type { FilterValues, Schema } from "@/types/contracts";

export function AttendanceTable({
  scope,
  revision,
  onReviewed,
}: {
  scope: FilterValues;
  revision: number;
  onReviewed: () => void;
}) {
  const [filters, setFilters] = useFilters(
    "/api/reports/employees",
    "employees",
    { limit: "10", sort_by: "employee_name", sort_order: "a_to_z" },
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
  const query = {
    ...filters,
    ...scope,
    offset: previousScope === scopeKey ? filters.offset : "0",
  };
  useEffect(() => {
    if (filters.offset !== "0") setFilters({ ...filters, offset: "0" });
  }, [scopeKey]);
  const resource = useResource(
    (signal) =>
      reportApi.employees(queryFor("/api/reports/employees", query), signal),
    JSON.stringify(query) + revision,
  );
  const result = resource.data;
  const update = (name: string, value: string) =>
    setFilters({ ...filters, [name]: value, offset: "0" });
  return (
    <section id="attendance" className="panel attendance-panel">
      <div className="panel-heading">
        <div>
          <div className="section-title">
            <h2>Employee attendance</h2>
            {result && <span className="count-badge">{result.total}</span>}
          </div>
          <p>Every scheduled day, matched against access-card records.</p>
        </div>
        <span className="table-caption">
          <span className="status-dot" /> Any valid punch counts as present
        </span>
      </div>
      <div className="table-toolbar">
        <label className="search-control">
          <Search size={17} />
          <span className="sr-only">Search employee name or code</span>
          <Input
            className="pl-9"
            placeholder="Search employee name or code…"
            maxLength={200}
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </label>
        <label className="attention-toggle">
          <input
            type="checkbox"
            className="size-4 accent-primary"
            checked={filters.needs_attention === "true"}
            onChange={(e) =>
              update("needs_attention", e.target.checked ? "true" : "")
            }
          />{" "}
          Needs attention only
        </label>
        <details className="table-filters">
          <summary>
            <SlidersHorizontal size={15} /> Filters & sorting
          </summary>
          <div className="table-filter-fields">
            <label>
              Finding
              <Select
                value={filters.finding ?? ""}
                onChange={(e) => update("finding", e.target.value)}
              >
                <option value="">All findings</option>
                <option value="all_recorded">All days recorded</option>
                <option value="some_missed">Some days missed</option>
                <option value="absent_all_days">
                  All expected days missed
                </option>
                <option value="not_scheduled">Not scheduled</option>
              </Select>
            </label>
            <label>
              HR review
              <Select
                value={filters.reviewed ?? ""}
                disabled={!scope.report_id}
                onChange={(e) => update("reviewed", e.target.value)}
              >
                <option value="">All employees</option>
                <option value="true">Reviewed</option>
                <option value="false">Not reviewed</option>
              </Select>
            </label>
            <label>
              Sort by
              <Select
                value={filters.sort_by}
                onChange={(e) => update("sort_by", e.target.value)}
              >
                {[
                  "employee_name",
                  "employee_code",
                  "manager_name",
                  "compliance",
                  "missed_days",
                ].map((key) => (
                  <option value={key} key={key}>
                    {key.replaceAll("_", " ")}
                  </option>
                ))}
              </Select>
            </label>
            <label>
              Order
              <Select
                value={filters.sort_order}
                onChange={(e) => update("sort_order", e.target.value)}
              >
                <option value="a_to_z">Ascending</option>
                <option value="z_to_a">Descending</option>
                <option value="latest">Latest</option>
                <option value="oldest">Oldest</option>
              </Select>
            </label>
            <label>
              Rows per page
              <Select
                value={filters.limit}
                onChange={(e) => update("limit", e.target.value)}
              >
                {[10, 25, 50, 100].map((value) => (
                  <option key={value} value={value}>
                    {value}
                  </option>
                ))}
              </Select>
            </label>
            <Button
              variant="ghost"
              onClick={() => {
                setSearch("");
                setFilters({
                  limit: "10",
                  offset: "0",
                  sort_by: "employee_name",
                  sort_order: "a_to_z",
                });
              }}
            >
              Clear filters
            </Button>
          </div>
        </details>
      </div>
      {!scope.report_id && (
        <div className="review-hint">
          Save this report for review to add HR decisions and notes.
        </div>
      )}
      {resource.loading ? (
        <div className="px-6">
          <Loading />
        </div>
      ) : resource.error ? (
        <div className="p-6">
          <ErrorNotice error={resource.error} retry={resource.refresh} />
        </div>
      ) : (
        result && (
          <>
            <div className="attendance-scroll">
              <table className="attendance-table">
                <thead>
                  <tr>
                    <th scope="col">Employee</th>
                    <th scope="col">Reporting manager</th>
                    <th scope="col">Expected days</th>
                    <th scope="col">Present days</th>
                    <th scope="col">Compliance</th>
                    <th scope="col">Attendance finding</th>
                    <th scope="col">HR review</th>
                  </tr>
                </thead>
                <tbody>
                  {result.data.map((employee) => (
                    <tr key={employee.employee_code}>
                      <td>
                        <button
                          className="employee-name"
                          onClick={() => setSelected(employee)}
                        >
                          <span className="employee-avatar">
                            {employee.employee_name
                              .split(" ")
                              .filter(Boolean)
                              .slice(0, 2)
                              .map((part) => part[0])
                              .join("")}
                          </span>
                          <span>
                            <strong>{employee.employee_name}</strong>
                            <small>{employee.employee_code}</small>
                          </span>
                        </button>
                      </td>
                      <td>{employee.manager_name}</td>
                      <td className="tabular-nums">
                        {employee.scheduled_days}
                      </td>
                      <td className="tabular-nums">
                        {employee.recorded_days}
                        <span className="days-denominator">
                          {" "}
                          / {employee.scheduled_days}
                        </span>
                      </td>
                      <td>
                        <span
                          className={cn(
                            "compliance-value",
                            employee.compliance === 100 && "complete",
                          )}
                        >
                          {employee.compliance === null
                            ? "—"
                            : percent(employee.compliance)}
                        </span>
                        {employee.compliance !== null && (
                          <progress
                            value={employee.compliance}
                            max={100}
                            aria-label={`${employee.employee_name} compliance`}
                          />
                        )}
                      </td>
                      <td>
                        <Badge
                          tone={
                            employee.finding === "all_recorded"
                              ? "good"
                              : employee.finding === "not_scheduled"
                                ? "neutral"
                                : "warning"
                          }
                        >
                          <span className="badge-dot" />
                          {employee.finding === "all_recorded"
                            ? "All days recorded"
                            : employee.finding === "not_scheduled"
                              ? "Not scheduled"
                              : `${employee.missed_days} ${employee.missed_days === 1 ? "day" : "days"} missed`}
                        </Badge>
                      </td>
                      <td>
                        <Button
                          variant="ghost"
                          className={cn(
                            "review-button",
                            employee.review?.reviewed && "reviewed",
                          )}
                          onClick={() => setSelected(employee)}
                        >
                          {employee.review?.reviewed ? (
                            <>
                              <CheckCircle2 size={14} /> Reviewed
                            </>
                          ) : (
                            <>
                              {" "}
                              {scope.report_id ? "Review" : "View days"}
                              <ArrowUpRight size={14} />
                            </>
                          )}
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {!result.data.length && (
              <div className="workspace-empty">
                <span className="empty-icon">
                  <Users size={23} />
                </span>
                <h3>
                  {search || filters.needs_attention || filters.finding
                    ? "No employees match your filters"
                    : "Your attendance report starts here"}
                </h3>
                <p>
                  {search || filters.needs_attention || filters.finding
                    ? "Clear a filter or search for a different name."
                    : "Add your roster and access-card records below, then generate a report for your dates."}
                </p>
                <a className="inline-link" href="#records">
                  Go to source records <ArrowUpRight size={15} />
                </a>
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
        <EmployeeDialog
          employee={selected}
          scope={scope}
          close={() => setSelected(null)}
          onReviewed={() => {
            onReviewed();
          }}
        />
      )}
    </section>
  );
}
