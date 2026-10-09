import { rosterApi } from "@/components/roster/Rosterapi";
import { ResourceList } from "@/components/ui/resourceList";
import { TabView } from "@/components/ui/tabs";
import { Badge } from "@/components/ui/primitives";
import { display } from "@/utils/format";

export default function Roster({ revision = 0 }: { revision?: number }) {
  return (
    <TabView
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
                meta: (
                  <p className="mb-4 text-xs text-muted-foreground">
                    Roster effective from {response.data.effective_from}
                  </p>
                ),
              })}
              columns={[
                { key: "employee_name", title: "Employee" },
                { key: "employee_code", title: "Code" },
                { key: "manager_name", title: "Reporting manager" },
                { key: "office_location", title: "Office" },
                {
                  key: "office_days",
                  title: "Office days",
                  render: (row) => (
                    <div className="flex flex-wrap gap-1">
                      {row.office_days.length ? (
                        row.office_days.map((day) => (
                          <Badge key={day}>{day.slice(0, 3)}</Badge>
                        ))
                      ) : (
                        <span className="text-muted-foreground">
                          Not scheduled
                        </span>
                      )}
                    </div>
                  ),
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
