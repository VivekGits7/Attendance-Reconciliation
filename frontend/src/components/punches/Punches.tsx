import { punchApi } from "@/components/punches/Punchesapi";
import { useState } from "react";
import { ArrowRight } from "lucide-react";
import { ResourceList, usePinnedFilter } from "@/components/ui/resourceList";
import { TabView } from "@/components/ui/tabs";
import { display } from "@/utils/format";

export default function Punches({ revision = 0 }: { revision?: number }) {
  const [tab, setTab] = useState("records");
  const pinRecords = usePinnedFilter("punches");
  return (
    <TabView
      value={tab}
      onChange={setTab}
      tabs={[
        {
          value: "records",
          label: "Card records",
          content: (
            <ResourceList
              path="/api/punches"
              namespace="punches"
              title="Access-card records"
              loader={punchApi.records}
              revision={revision}
              initial={{ limit: "10" }}
              select={(response) => ({ ...response, rows: response.data })}
              columns={[
                { key: "employee_code", title: "Employee code" },
                { key: "attendance_date", title: "Date" },
                {
                  key: "first_punch",
                  title: "First punch",
                  render: (row) => display(row.first_punch),
                },
                {
                  key: "last_punch",
                  title: "Last punch",
                  render: (row) => display(row.last_punch),
                },
              ]}
              rowKey={(row) => row.punch_id}
            />
          ),
        },
        {
          value: "imports",
          label: "Import history",
          content: (
            <ResourceList
              path="/api/punches/imports"
              namespace="imports"
              title="Import history"
              loader={punchApi.imports}
              revision={revision}
              initial={{ limit: "10" }}
              select={(response) => ({ ...response, rows: response.data })}
              columns={[
                { key: "file_name", title: "Source file" },
                { key: "added", title: "Days added" },
                { key: "skipped", title: "Duplicates skipped" },
                { key: "date_from", title: "From" },
                { key: "date_to", title: "To" },
                { key: "created_at", title: "Imported" },
              ]}
              rowKey={(row) => row.punch_import_id}
              actions={(row) => (
                <button
                  type="button"
                  className="inline-link history-link"
                  onClick={() => {
                    pinRecords(
                      "punch_import_id",
                      row.punch_import_id,
                      `records from ${row.file_name}`,
                    );
                    setTab("records");
                  }}
                >
                  View records <ArrowRight size={14} />
                </button>
              )}
            />
          ),
        },
        {
          value: "unmatched",
          label: "Unmatched codes",
          content: (
            <ResourceList
              path="/api/punches/unmatched"
              namespace="unmatched"
              title="Card codes missing from the roster"
              loader={punchApi.unmatched}
              revision={revision}
              initial={{ limit: "10" }}
              select={(response) => ({ ...response, rows: response.data })}
              columns={[
                { key: "employee_code", title: "Employee code" },
                { key: "days", title: "Recorded days" },
                { key: "first_date", title: "First seen" },
                { key: "last_date", title: "Last seen" },
              ]}
              rowKey={(row) => row.employee_code}
            />
          ),
        },
      ]}
    />
  );
}
