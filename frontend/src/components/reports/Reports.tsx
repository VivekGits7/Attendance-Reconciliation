import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { reportApi } from "@/components/reports/Reportsapi";
import { ReportActions } from "@/components/reports/ReportActions";
import { EmployeeDialog } from "@/components/reports/EmployeeDialog";
import { ResourceList, useFilters } from "@/components/ui/resourceList";
import { TabView } from "@/components/ui/tabs";
import { Button } from "@/components/ui/button";
import { Badge, PageTitle } from "@/components/ui/primitives";
import { lastWeek, label, percent } from "@/utils/format";
import type { Schema } from "@/types/contracts";

export default function Reports() {
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const tab = params.get("tab") ?? "employees";
  const [scope] = useFilters("/api/reports/employees", "employees", lastWeek());
  const [managerScope] = useFilters(
    "/api/reports/managers",
    "managers",
    lastWeek(),
  );
  const [selected, setSelected] = useState<Schema<"ReportEmployeeItem"> | null>(
    null,
  );
  const [revision, setRevision] = useState(0);
  return (
    <>
      <PageTitle
        title="Attendance reports"
        description="Search employee findings, compare managers, and review attendance in saved snapshots. Dates default to the last complete week."
        action={
          <ReportActions
            scope={
              tab === "saved"
                ? lastWeek()
                : tab === "managers"
                  ? managerScope
                  : scope
            }
            onSaved={() => setRevision((value) => value + 1)}
          />
        }
      />
      {tab !== "saved" &&
        (tab === "managers" ? managerScope : scope).report_id && (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-surface px-4 py-3">
            <Badge tone="good">Saved snapshot selected</Badge>
            <Button
              variant="ghost"
              onClick={() => navigate(`/reports?tab=${tab}`)}
            >
              Return to live attendance
            </Button>
          </div>
        )}
      <TabView
        value={tab}
        onChange={(value) =>
          setParams((previous) => {
            previous.set("tab", value);
            return previous;
          })
        }
        tabs={[
          {
            value: "employees",
            label: "Employees",
            content: (
              <ResourceList
                path="/api/reports/employees"
                namespace="employees"
                initial={lastWeek()}
                title="Employee attendance"
                loader={reportApi.employees}
                revision={revision}
                select={(response) => ({ ...response, rows: response.data })}
                columns={[
                  { key: "employee_code", title: "Code" },
                  { key: "employee_name", title: "Employee" },
                  { key: "manager_name", title: "Manager" },
                  { key: "scheduled_days", title: "Expected" },
                  { key: "recorded_days", title: "Recorded" },
                  { key: "missed_days", title: "Missed" },
                  {
                    key: "compliance",
                    render: (row) => percent(row.compliance),
                  },
                  {
                    key: "finding",
                    render: (row) => (
                      <Badge
                        tone={
                          row.finding === "all_recorded"
                            ? "good"
                            : row.finding === "not_scheduled"
                              ? "neutral"
                              : "warning"
                        }
                      >
                        {label(row.finding)}
                      </Badge>
                    ),
                  },
                  {
                    key: "review",
                    title: "HR review",
                    render: (row) =>
                      row.review ? (
                        row.review.reviewed ? (
                          <Badge tone="good">Reviewed</Badge>
                        ) : (
                          "Pending"
                        )
                      ) : (
                        "Live report"
                      ),
                  },
                ]}
                rowKey={(row) => row.employee_code}
                actions={(row) => (
                  <Button variant="secondary" onClick={() => setSelected(row)}>
                    Days & review
                  </Button>
                )}
              />
            ),
          },
          {
            value: "managers",
            label: "Manager compliance",
            content: (
              <ResourceList
                path="/api/reports/managers"
                namespace="managers"
                initial={lastWeek()}
                title="Manager compliance"
                loader={reportApi.managers}
                revision={revision}
                select={(response) => ({ ...response, rows: response.data })}
                columns={[
                  { key: "rank", title: "#" },
                  { key: "manager_name", title: "Manager" },
                  { key: "employees" },
                  { key: "expected_days", title: "Expected" },
                  { key: "present_days", title: "Present" },
                  { key: "absent_days", title: "Absent" },
                  {
                    key: "compliance",
                    render: (row) => percent(row.compliance),
                  },
                  { key: "needs_attention" },
                ]}
                rowKey={(row) => row.manager_name}
                actions={(row) => (
                  <Button
                    variant="secondary"
                    onClick={() => {
                      const query = new URLSearchParams({ tab: "employees" });
                      for (const key of ["date_from", "date_to", "report_id"])
                        if (managerScope[key])
                          query.set(`employees.${key}`, managerScope[key]);
                      query.set("employees.manager_name", row.manager_name);
                      navigate(`/reports?${query}`);
                    }}
                  >
                    View team
                  </Button>
                )}
              />
            ),
          },
          {
            value: "saved",
            label: "Saved snapshots",
            content: (
              <ResourceList
                path="/api/reports"
                namespace="saved"
                title="Saved attendance reports"
                loader={reportApi.saved}
                revision={revision}
                select={(response) => ({ ...response, rows: response.data })}
                columns={[
                  { key: "label", title: "Report" },
                  { key: "date_from" },
                  { key: "date_to" },
                  { key: "employees" },
                  {
                    key: "compliance",
                    render: (row) => percent(row.compliance),
                  },
                  { key: "reviewed" },
                  { key: "needs_attention" },
                  { key: "created_at" },
                ]}
                rowKey={(row) => row.report_id}
                actions={(row) => (
                  <>
                    <Button
                      variant="secondary"
                      onClick={() =>
                        navigate(
                          `/reports?tab=employees&employees.report_id=${encodeURIComponent(row.report_id)}`,
                        )
                      }
                    >
                      Open
                    </Button>
                    <Button
                      variant="ghost"
                      onClick={() =>
                        navigate(
                          `/?overview.report_id=${encodeURIComponent(row.report_id)}`,
                        )
                      }
                    >
                      Overview
                    </Button>
                  </>
                )}
              />
            ),
          },
        ]}
      />
      {selected && (
        <EmployeeDialog
          key={selected.employee_code}
          employee={selected}
          scope={scope}
          close={() => setSelected(null)}
          onReviewed={() => setRevision((value) => value + 1)}
        />
      )}
    </>
  );
}
