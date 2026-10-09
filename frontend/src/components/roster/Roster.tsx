import { rosterApi } from "@/components/roster/Rosterapi";
import { useState } from "react";
import { ArrowRight } from "lucide-react";
import { ResourceList, usePinnedFilter } from "@/components/ui/resourceList";
import { TabView } from "@/components/ui/tabs";
import { Badge } from "@/components/ui/primitives";
import { display } from "@/utils/format";
import { WeekStrip } from "@/components/roster/WeekStrip";

export default function Roster({ revision = 0 }: { revision?: number }) {
  const [tab, setTab] = useState("employees");
  const pinEmployees = usePinnedFilter("roster");
  return (
    <TabView
      value={tab}
      onChange={setTab}
      tabs={[
        {
          value: "employees",
          label: "Employees",
          content: (
            <ResourceList
              path="/api/roster/employees"
              namespace="roster"
              title="Your employee roster"
              loader={rosterApi.employees}
              revision={revision}
              initial={{ limit: "10" }}
              select={(response) => ({
                ...response,
                rows: response.data.employees,
                meta: `Effective from ${new Date(
                  `${response.data.effective_from}T00:00:00`,
                ).toLocaleDateString("en-IN", {
                  day: "numeric",
                  month: "short",
                  year: "numeric",
                })}`,
              })}
              columns={[
                { key: "employee_name", title: "Employee" },
                { key: "employee_code", title: "Code" },
                { key: "manager_name", title: "Reporting manager" },
                { key: "office_location", title: "Office" },
                {
                  key: "office_days",
                  title: "Office days",
                  render: (row) => <WeekStrip days={row.office_days} />,
                },
              ]}
              rowKey={(row) => row.employee_code}
            />
          ),
        },
        {
          value: "versions",
          label: "Roster versions",
          content: (
            <ResourceList
              path="/api/roster/versions"
              namespace="versions"
              title="Roster history"
              loader={rosterApi.versions}
              revision={revision}
              initial={{ limit: "10" }}
              select={(response) => ({ ...response, rows: response.data })}
              columns={[
                { key: "file_name", title: "Source file" },
                { key: "effective_from", title: "Effective from" },
                { key: "employee_count", title: "Employees" },
                { key: "manager_count", title: "Managers" },
                {
                  key: "in_use_today",
                  title: "Status",
                  render: (row) => (
                    <Badge tone={row.in_use_today ? "good" : "neutral"}>
                      {row.in_use_today ? "Current roster" : "Saved version"}
                    </Badge>
                  ),
                },
                {
                  key: "created_at",
                  title: "Saved",
                  render: (row) => display(row.created_at),
                },
              ]}
              rowKey={(row) => row.roster_version_id}
              actions={(row) => (
                <button
                  type="button"
                  className="inline-link history-link"
                  onClick={() => {
                    pinEmployees(
                      "roster_version_id",
                      row.roster_version_id,
                      `employees from ${row.file_name}`,
                    );
                    setTab("employees");
                  }}
                >
                  View employees <ArrowRight size={14} />
                </button>
              )}
            />
          ),
        },
        {
          value: "managers",
          label: "Manager directory",
          content: (
            <ResourceList
              path="/api/roster/managers"
              namespace="directory"
              title="Reporting managers"
              loader={rosterApi.managers}
              revision={revision}
              initial={{ limit: "10" }}
              select={(response) => ({ ...response, rows: response.data })}
              columns={[
                { key: "manager_name", title: "Reporting manager" },
                { key: "employee_count", title: "Team size" },
              ]}
              rowKey={(row) => row.manager_name}
            />
          ),
        },
      ]}
    />
  );
}
