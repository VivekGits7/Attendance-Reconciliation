import { useState } from "react";
import {
  Clock3,
  FileSpreadsheet,
  CalendarDays,
  CheckCircle2,
  Download,
  Bookmark,
  History,
} from "lucide-react";
import { activityApi } from "@/components/activity/Activityapi";
import { FilterPanel } from "@/components/ui/filters";
import { useFilters } from "@/components/ui/resourceList";
import { useResource } from "@/hooks/useResource";
import { ErrorNotice, Loading } from "@/components/ui/primitives";
import { RecordDetails, Pagination } from "@/components/ui/data";
import { Modal } from "@/components/ui/dialog";
import { queryFor } from "@/utils/api";
import { label } from "@/utils/format";
import type { Schema } from "@/types/contracts";

const activityLabels: Record<string, string> = {
  roster_version_created: "Employee roster updated",
  roster_duplicate_skipped: "Existing roster retained",
  punch_file_duplicate_skipped: "Existing card import retained",
  punch_import_completed: "Access-card records imported",
  punch_import_blocked: "Import conflicts detected",
  holiday_created: "Office holiday added",
  holiday_deleted: "Office holiday removed",
  report_saved: "Attendance report saved",
  review_updated: "Employee attendance reviewed",
  report_exported: "Attendance report exported",
};
export default function Activity({ revision = 0 }: { revision?: number }) {
  const [filters, setFilters] = useFilters("/api/activity", "activity", {
    limit: "5",
  });
  const [selected, setSelected] = useState<Schema<"ActivityItem"> | null>(null);
  const resource = useResource(
    (signal) => activityApi.list(queryFor("/api/activity", filters), signal),
    JSON.stringify(filters) + revision,
  );
  const result = resource.data;
  return (
    <section id="activity" className="activity-section">
      <div className="section-heading">
        <div className="heading-inline">
          <h2 className="flex items-center gap-2">
            <History size={18} className="text-primary" /> Workspace activity
          </h2>
          <p>A clear trail of the changes and decisions made here.</p>
        </div>
        <span className="small-label">Most recent first</span>
      </div>
      <div className="panel activity-panel">
        <FilterPanel
          path="/api/activity"
          value={filters}
          onChange={setFilters}
        />
        {resource.loading ? (
          <Loading />
        ) : resource.error ? (
          <ErrorNotice error={resource.error} retry={resource.refresh} />
        ) : (
          result && (
            <>
              {result.data.length ? (
                <ol className="activity-timeline">
                  {result.data.map((event) => {
                    const Icon = event.action.includes("holiday")
                      ? CalendarDays
                      : event.action.includes("export")
                        ? Download
                        : event.action.includes("review")
                          ? CheckCircle2
                          : event.action.includes("report")
                            ? Bookmark
                            : FileSpreadsheet;
                    return (
                      <li key={event.audit_event_id}>
                        <span className="activity-icon">
                          <Icon size={17} />
                        </span>
                        <button
                          className="activity-event"
                          onClick={() => setSelected(event)}
                        >
                          <strong>
                            {activityLabels[event.action] ??
                              label(event.action)}
                          </strong>
                          <span>
                            {event.details.file_name ||
                              event.details.label ||
                              event.details.description ||
                              event.details.note ||
                              event.employee_code ||
                              "Workspace updated"}
                            {event.actor && ` · ${event.actor}`}
                          </span>
                        </button>
                        <time dateTime={event.created_at}>
                          {new Date(event.created_at).toLocaleString("en-IN", {
                            day: "numeric",
                            month: "short",
                            hour: "2-digit",
                            minute: "2-digit",
                          })}
                        </time>
                      </li>
                    );
                  })}
                </ol>
              ) : (
                <div className="activity-empty">
                  <Clock3 size={23} />
                  <div>
                    <h3>Your workspace history starts here</h3>
                    <p>
                      Imports, saved reports, holiday changes, and HR reviews
                      will appear here.
                    </p>
                  </div>
                </div>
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
        description="Details recorded when this change was made."
      >
        {selected && <RecordDetails value={selected} />}
      </Modal>
    </section>
  );
}
