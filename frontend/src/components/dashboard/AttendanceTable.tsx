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
import { Badge, ErrorNotice, Input, Loading } from "@/components/ui/primitives";
import { Dropdown } from "@/components/ui/Dropdown";
import { ManagerInput } from "@/components/ui/ManagerInput";
import { Pagination } from "@/components/ui/data";
import { useResource } from "@/hooks/useResource";
import { useFilters } from "@/components/ui/resourceList";
import { queryFor } from "@/utils/api";
import { percent } from "@/utils/format";
import { cn } from "@/utils/cn";
import type { FilterValues, Schema } from "@/types/contracts";

const FINDING_OPTIONS = [
  { value: "", label: "All findings" },
  { value: "all_recorded", label: "All days recorded" },
  { value: "some_missed", label: "Some days missed" },
  { value: "absent_all_days", label: "All expected days missed" },
  { value: "not_scheduled", label: "Not scheduled" },
];
const REVIEW_OPTIONS = [
  { value: "", label: "All employees" },
  { value: "true", label: "Reviewed" },
  { value: "false", label: "Not reviewed" },
];
const SORT_OPTIONS = [
  { value: "employee_name", label: "Employee name" },
  { value: "employee_code", label: "Employee code" },
  { value: "manager_name", label: "Manager name" },
  { value: "compliance", label: "Compliance" },
  { value: "missed_days", label: "Missed days" },
];
const ORDER_OPTIONS = [
  { value: "a_to_z", label: "Ascending" },
  { value: "z_to_a", label: "Descending" },
  { value: "latest", label: "Latest" },
  { value: "oldest", label: "Oldest" },
];
const LIMIT_OPTIONS = ["10", "25", "50", "100"].map((value) => ({ value, label: value }));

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
  const [showFilters, setShowFilters] = useState(false);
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
    manager_name: scope.manager_name || filters.manager_name || "",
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
        <button
          type="button"
          className={cn("table-filters-toggle", showFilters && "active")}
          aria-expanded={showFilters}
          aria-controls="attendance-filters"
          onClick={() => setShowFilters(!showFilters)}
        >
          <SlidersHorizontal size={15} /> Filters & sorting
        </button>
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
        {showFilters && (
        <div id="attendance-filters" className="table-filter-fields">
          <label>
            Reporting manager
            <ManagerInput
              value={scope.manager_name || filters.manager_name || ""}
              scope={scope}
              disabled={Boolean(scope.manager_name)}
              onChange={(value) => update("manager_name", value)}
            />
          </label>
          <label>
            Finding
            <Dropdown
              ariaLabel="Finding"
              value={filters.finding ?? ""}
              onChange={(value) => update("finding", value)}
              options={FINDING_OPTIONS}
            />
          </label>
          <label>
            HR review
            <Dropdown
              ariaLabel="HR review"
              value={filters.reviewed ?? ""}
              disabled={!scope.report_id}
              onChange={(value) => update("reviewed", value)}
              options={REVIEW_OPTIONS}
            />
          </label>
          <label>
            Sort by
            <Dropdown
              ariaLabel="Sort by"
              value={filters.sort_by}
              onChange={(value) => update("sort_by", value)}
              options={SORT_OPTIONS}
            />
          </label>
          <label>
            Order
            <Dropdown
              ariaLabel="Order"
              value={filters.sort_order}
              onChange={(value) => update("sort_order", value)}
              options={ORDER_OPTIONS}
            />
          </label>
          <label>
            Rows per page
            <Dropdown
              ariaLabel="Rows per page"
              value={filters.limit}
              onChange={(value) => update("limit", value)}
              options={LIMIT_OPTIONS}
            />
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
        )}
      </div>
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
                  {search || filters.needs_attention || filters.finding || filters.manager_name
                    ? "No employees match your filters"
                    : "Your attendance report starts here"}
                </h3>
                <p>
                  {search || filters.needs_attention || filters.finding || filters.manager_name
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
