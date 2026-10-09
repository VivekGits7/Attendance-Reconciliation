import { activityApi } from "@/components/activity/Activityapi";
import { Badge, PageTitle } from "@/components/ui/primitives";
import { ResourceList } from "@/components/ui/resourceList";
import { label } from "@/utils/format";

export default function Activity() {
  return (
    <>
      <PageTitle
        title="Activity"
        description="Trace imports, roster changes, holidays, saved reports, reviews, and exports by date, action, or employee."
      />
      <ResourceList
        path="/api/activity"
        namespace="activity"
        title="Workspace activity"
        loader={activityApi.list}
        select={(response) => ({ ...response, rows: response.data })}
        columns={[
          { key: "created_at", title: "When" },
          {
            key: "action",
            render: (row) => <Badge>{label(row.action)}</Badge>,
          },
          { key: "entity_type", title: "Record type" },
          { key: "employee_code" },
          { key: "actor", title: "Performed by" },
        ]}
        rowKey={(row) => row.audit_event_id}
      />
    </>
  );
}
