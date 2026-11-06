import { useState } from "react";
import { activityApi } from "@/components/activity/Activityapi";
import { FilterPanel } from "@/components/ui/filters";
import { useFilters } from "@/components/ui/resourceList";
import { useResource } from "@/hooks/useResource";
import { Empty, ErrorNotice, Loading } from "@/components/ui/primitives";
import { RecordDetails, Pagination, SortButton } from "@/components/ui/data";
import { Modal } from "@/components/ui/dialog";
import { InfoTip } from "@/components/ui/InfoTip";
import { queryFor } from "@/utils/api";
import { label } from "@/utils/format";
import type { Schema } from "@/types/contracts";

const activityLabels: Record<string, string> = {
  roster_version_created: "Roster uploaded",
  roster_duplicate_skipped: "Same roster uploaded again",
  punch_file_duplicate_skipped: "Same swipe file uploaded again",
  punch_import_completed: "Swipes uploaded",
  punch_import_blocked: "Swipe upload blocked",
  holiday_created: "Holiday added",
  holiday_deleted: "Holiday removed",
  report_saved: "Report saved",
  review_updated: "Employee reviewed",
  report_exported: "Report exported",
  remark_keyword_created: "Remark keyword added",
  remark_keyword_updated: "Remark keyword updated",
  remark_keyword_deleted: "Remark keyword removed",
  remark_override_saved: "Remark decision saved",
  manager_packs_exported: "Manager packs downloaded",
  actions_imported: "Manager actions recorded",
};

export default function Activity({ revision = 0 }: { revision?: number }) {
  const [filters, setFilters] = useFilters("/api/activity", "activity");
  const [selected, setSelected] = useState<Schema<"ActivityItem"> | null>(null);
  const resource = useResource(
    (signal) => activityApi.list(queryFor("/api/activity", filters), signal),
    JSON.stringify(filters) + revision,
  );
  const result = resource.data;
  const sort = {
    by: filters.sort_by,
    order: filters.sort_order,
    onChange: (by: string, order: string) =>
      setFilters({ ...filters, sort_by: by, sort_order: order, offset: "0" }),
  };
  return (
    <section id="activity" className="panel">
      <div className="panel-heading">
        <h2 className="flex items-center gap-0.5">
          Activity
          <InfoTip
            label="Activity"
            means="A log of uploads, exports, remark decisions and holiday changes, with who did each one."
            use="Trace when something changed and who changed it. Select a row for full details."
          />
        </h2>
      </div>
      <div className="panel-body resource-list">
        <FilterPanel
          path="/api/activity"
          value={filters}
          onChange={setFilters}
        />
        {resource.loading ? (
          <Loading rows={Number(filters.limit) || 10} />
        ) : resource.error ? (
          <ErrorNotice error={resource.error} retry={resource.refresh} />
        ) : (
          result && (
            <>
              {result.data.length ? (
                <div className="activity-table">
                  <div className="activity-row activity-head">
                    <SortButton title="When" sortKey="created_at" sort={sort} />
                    <SortButton
                      title="What happened"
                      sortKey="action"
                      sort={sort}
                    />
                    <span>Details</span>
                    <span>By</span>
                  </div>
                  <ol className="activity-list">
                    {result.data.map((event) => (
                      <li key={event.audit_event_id}>
                        <button
                          type="button"
                          className="activity-row"
                          onClick={() => setSelected(event)}
                        >
                          <time dateTime={event.created_at}>
                            {new Date(event.created_at).toLocaleString(
                              "en-IN",
                              {
                                day: "numeric",
                                month: "short",
                                hour: "2-digit",
                                minute: "2-digit",
                              },
                            )}
                          </time>
                          <strong>
                            {activityLabels[event.action] ??
                              label(event.action)}
                          </strong>
                          <span className="activity-detail">
                            {event.details.file_name ||
                              event.details.label ||
                              event.details.description ||
                              event.details.keyword ||
                              event.details.remark ||
                              event.details.note ||
                              event.employee_code}
                          </span>
                          <span className="activity-actor">{event.actor}</span>
                        </button>
                      </li>
                    ))}
                  </ol>
                </div>
              ) : (
                <Empty message="No activity yet. Uploads, saved reports, remark decisions and holiday changes appear here." />
              )}
              <Pagination
                total={result.total}
                limit={result.limit}
                offset={result.offset}
                count={result.data.length}
                onChange={(offset) =>
                  setFilters({ ...filters, offset: String(offset) })
                }
              />
            </>
          )
        )}
      </div>
      <Modal
        open={selected !== null}
        onOpenChange={(open) => {
          if (!open) setSelected(null);
        }}
        title={
          selected
            ? (activityLabels[selected.action] ?? label(selected.action))
            : "Activity details"
        }
        description="What was recorded when this happened."
      >
        {selected && (
          <RecordDetails
            value={{
              when: selected.created_at,
              by: selected.actor,
              employee_code: selected.employee_code,
              ...selected.details,
            }}
          />
        )}
      </Modal>
    </section>
  );
}
