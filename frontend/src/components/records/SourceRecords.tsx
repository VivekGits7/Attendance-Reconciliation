import { useState } from "react";
import { ArrowRight } from "lucide-react";
import { punchApi } from "@/components/punches/Punchesapi";
import { rosterApi } from "@/components/roster/Rosterapi";
import { WeekStrip } from "@/components/roster/WeekStrip";
import { Badge } from "@/components/ui/primitives";
import { ResourceList, usePinnedFilter } from "@/components/ui/resourceList";
import { TabView } from "@/components/ui/tabs";
import { display } from "@/utils/format";

export default function SourceRecords({ revision }: { revision: number }) {
  const [tab, setTab] = useState("employees");
  const pinEmployees = usePinnedFilter("roster");
  const pinSwipes = usePinnedFilter("punches");
  return (
    <section id="records" className="panel">
      <div className="panel-heading">
        <h2>Source records</h2>
      </div>
      <div className="panel-body">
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
                  loader={rosterApi.employees}
                  revision={revision}
                  select={(response) => ({
                    ...response,
                    rows: response.data.employees,
                    meta: `Roster effective from ${new Date(
                      `${response.data.effective_from}T00:00:00`,
                    ).toLocaleDateString("en-IN", {
                      day: "numeric",
                      month: "short",
                      year: "numeric",
                    })}`,
                  })}
                  columns={[
                    {
                      key: "employee_name",
                      title: "Employee",
                      render: (row) => (
                        <span className="person-cell">
                          <strong>{row.employee_name}</strong>
                          <small>{row.employee_code}</small>
                        </span>
                      ),
                    },
                    { key: "manager_name", title: "Manager" },
                    { key: "department", title: "Department" },
                    { key: "category", title: "Category" },
                    { key: "office_location", title: "Office" },
                    {
                      key: "office_days",
                      title: "Office days",
                      render: (row) => <WeekStrip days={row.office_days} />,
                    },
                    { key: "remarks", title: "Remarks" },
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
                  loader={rosterApi.versions}
                  revision={revision}
                  select={(response) => ({ ...response, rows: response.data })}
                  columns={[
                    { key: "file_name", title: "File" },
                    { key: "effective_from", title: "Effective from" },
                    { key: "employee_count", title: "Employees" },
                    { key: "manager_count", title: "Managers" },
                    {
                      key: "in_use_today",
                      title: "Status",
                      render: (row) => (
                        <Badge tone={row.in_use_today ? "good" : "neutral"}>
                          {row.in_use_today ? "Current" : "Saved"}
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
              label: "Managers",
              content: (
                <ResourceList
                  path="/api/roster/managers"
                  namespace="directory"
                  loader={rosterApi.managers}
                  revision={revision}
                  select={(response) => ({ ...response, rows: response.data })}
                  columns={[
                    { key: "manager_name", title: "Manager" },
                    { key: "employee_count", title: "Team size" },
                  ]}
                  rowKey={(row) => row.manager_name}
                />
              ),
            },
            {
              value: "swipes",
              label: "Swipes",
              content: (
                <ResourceList
                  path="/api/punches"
                  namespace="punches"
                  loader={punchApi.records}
                  revision={revision}
                  select={(response) => ({ ...response, rows: response.data })}
                  columns={[
                    { key: "employee_code", title: "Code" },
                    { key: "attendance_date", title: "Date" },
                    {
                      key: "first_punch",
                      title: "First swipe",
                      render: (row) => display(row.first_punch),
                    },
                    {
                      key: "last_punch",
                      title: "Last swipe",
                      render: (row) => display(row.last_punch),
                    },
                  ]}
                  rowKey={(row) => row.punch_id}
                />
              ),
            },
            {
              value: "imports",
              label: "Swipe uploads",
              content: (
                <ResourceList
                  path="/api/punches/imports"
                  namespace="imports"
                  loader={punchApi.imports}
                  revision={revision}
                  select={(response) => ({ ...response, rows: response.data })}
                  columns={[
                    { key: "file_name", title: "File" },
                    { key: "added", title: "Days added" },
                    { key: "skipped", title: "Duplicates skipped" },
                    { key: "date_from", title: "From" },
                    { key: "date_to", title: "To" },
                    { key: "created_at", title: "Uploaded" },
                  ]}
                  rowKey={(row) => row.punch_import_id}
                  actions={(row) => (
                    <button
                      type="button"
                      className="inline-link history-link"
                      onClick={() => {
                        pinSwipes(
                          "punch_import_id",
                          row.punch_import_id,
                          `swipes from ${row.file_name}`,
                        );
                        setTab("swipes");
                      }}
                    >
                      View swipes <ArrowRight size={14} />
                    </button>
                  )}
                />
              ),
            },
            {
              value: "unmatched",
              label: "Codes not on roster",
              content: (
                <ResourceList
                  path="/api/punches/unmatched"
                  namespace="unmatched"
                  loader={punchApi.unmatched}
                  revision={revision}
                  select={(response) => ({ ...response, rows: response.data })}
                  columns={[
                    { key: "employee_code", title: "Code" },
                    { key: "card_name", title: "Name on card" },
                    { key: "days", title: "Days with swipes" },
                    { key: "first_date", title: "First seen" },
                    { key: "last_date", title: "Last seen" },
                  ]}
                  rowKey={(row) => row.employee_code}
                />
              ),
            },
          ]}
        />
      </div>
    </section>
  );
}
