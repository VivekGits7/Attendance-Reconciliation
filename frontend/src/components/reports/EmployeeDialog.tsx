import { useState } from "react";
import { reportApi } from "@/components/reports/Reportsapi";
import { Modal } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import {
  Badge,
  Card,
  ErrorNotice,
  Field,
  Input,
  Loading,
  Select,
} from "@/components/ui/primitives";
import { DataTable, RecordDetails } from "@/components/ui/data";
import { useResource } from "@/hooks/useResource";
import { errorMessage } from "@/redux/axios";
import { queryFor } from "@/utils/api";
import { label, percent } from "@/utils/format";
import { showToast } from "@/utils/toast";
import type { FilterValues, Schema } from "@/types/contracts";

export function EmployeeDialog({
  employee,
  scope,
  close,
  onReviewed,
}: {
  employee: Schema<"ReportEmployeeItem">;
  scope: FilterValues;
  close: () => void;
  onReviewed: () => void;
}) {
  const [daysScope, setDaysScope] = useState<FilterValues>({
    date_from: scope.date_from ?? "",
    date_to: scope.date_to ?? "",
    report_id: scope.report_id ?? "",
  });
  const [draft, setDraft] = useState(daysScope);
  const [reviewed, setReviewed] = useState(employee.review?.reviewed ?? false);
  const [note, setNote] = useState(employee.review?.note ?? "");
  const [noteMode, setNoteMode] = useState<"replace" | "keep" | "clear">(
    "replace",
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [savedReview, setSavedReview] = useState<Schema<"ReviewUpdateData">>();
  const resource = useResource(
    (signal) =>
      reportApi.days(
        employee.employee_code,
        queryFor("/api/reports/employees/{employee_code}/days", daysScope),
        signal,
      ),
    employee.employee_code + JSON.stringify(daysScope),
  );
  return (
    <Modal
      open
      onOpenChange={(open) => {
        if (!open && !busy) close();
      }}
      title={employee.employee_name}
      description={`${employee.employee_code} · ${employee.manager_name}`}
    >
      <div className="space-y-6">
        <Card title="Daily attendance">
          <form
            className="mb-5 space-y-4"
            onSubmit={(event) => {
              event.preventDefault();
              setDaysScope(draft);
            }}
          >
            <div className="grid gap-4 sm:grid-cols-3">
              <Field label="From date">
                <Input
                  type="date"
                  value={draft.date_from}
                  onChange={(event) =>
                    setDraft({ ...draft, date_from: event.target.value })
                  }
                  disabled={Boolean(draft.report_id)}
                />
              </Field>
              <Field label="To date">
                <Input
                  type="date"
                  value={draft.date_to}
                  onChange={(event) =>
                    setDraft({ ...draft, date_to: event.target.value })
                  }
                  disabled={Boolean(draft.report_id)}
                />
              </Field>
              <Field label="Saved report ID">
                <Input
                  value={draft.report_id}
                  onChange={(event) =>
                    setDraft({ ...draft, report_id: event.target.value })
                  }
                />
              </Field>
            </div>
            <Button type="submit" variant="secondary">
              Load daily attendance
            </Button>
          </form>
          {resource.loading ? (
            <Loading />
          ) : resource.error ? (
            <ErrorNotice error={resource.error} retry={resource.refresh} />
          ) : (
            resource.data && (
              <>
                <p className="mb-4 text-sm text-muted-foreground">
                  {resource.data.data.recorded_days} /{" "}
                  {resource.data.data.scheduled_days} expected days recorded ·{" "}
                  {percent(resource.data.data.compliance)}
                </p>
                <DataTable
                  rows={resource.data.data.days}
                  columns={[
                    { key: "date" },
                    { key: "weekday" },
                    {
                      key: "status",
                      render: (row) => (
                        <Badge
                          tone={
                            row.status === "present"
                              ? "good"
                              : row.status === "absent"
                                ? "warning"
                                : "neutral"
                          }
                        >
                          {label(row.status)}
                        </Badge>
                      ),
                    },
                    { key: "first_punch" },
                    { key: "last_punch" },
                    { key: "holiday" },
                  ]}
                  rowKey={(row) => row.date}
                />
                <details className="mt-4">
                  <summary className="min-h-11 cursor-pointer text-sm font-medium">
                    Employee report details
                  </summary>
                  <RecordDetails
                    value={{ ...resource.data.data, days: undefined }}
                  />
                </details>
              </>
            )
          )}
        </Card>
        <Card title="HR review">
          {scope.report_id ? (
            <form
              className="space-y-4"
              onSubmit={async (event) => {
                event.preventDefault();
                setBusy(true);
                setError("");
                try {
                  const response = await reportApi.review(
                    scope.report_id,
                    employee.employee_code,
                    {
                      reviewed,
                      ...(noteMode === "keep"
                        ? {}
                        : { note: noteMode === "clear" ? "" : note }),
                    },
                  );
                  setSavedReview(response.data);
                  onReviewed();
                  showToast(response.message);
                } catch (reason) {
                  setError(errorMessage(reason));
                } finally {
                  setBusy(false);
                }
              }}
            >
              <label className="flex min-h-11 items-center gap-3 text-sm">
                <input
                  type="checkbox"
                  checked={reviewed}
                  onChange={(event) => setReviewed(event.target.checked)}
                  className="size-5 accent-primary"
                />
                Mark this employee reviewed
              </label>
              <Field label="Note update">
                <Select
                  value={noteMode}
                  onChange={(event) =>
                    setNoteMode(event.target.value as typeof noteMode)
                  }
                >
                  <option value="replace">Save this note</option>
                  <option value="keep">Keep the existing note</option>
                  <option value="clear">Clear the existing note</option>
                </Select>
              </Field>
              {noteMode === "replace" && (
                <Field label="Review note" hint="Up to 2,000 characters.">
                  <textarea
                    value={note}
                    maxLength={2000}
                    onChange={(event) => setNote(event.target.value)}
                  />
                </Field>
              )}
              {error && <ErrorNotice error={error} />}
              <Button type="submit" busy={busy}>
                Save review
              </Button>
              {savedReview && <RecordDetails value={savedReview} />}
            </form>
          ) : (
            <p className="text-sm leading-6 text-muted-foreground">
              Save a report snapshot and open it to record HR reviews.
            </p>
          )}
        </Card>
        <details>
          <summary className="min-h-11 cursor-pointer text-sm font-medium">
            Attendance finding & missed dates
          </summary>
          <RecordDetails value={employee} />
        </details>
      </div>
    </Modal>
  );
}
