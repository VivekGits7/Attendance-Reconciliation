import { useState } from "react";
import { CheckCircle2, CalendarDays } from "lucide-react";
import { reportApi } from "@/components/reports/Reportsapi";
import { Modal } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { ErrorNotice, Field, Loading } from "@/components/ui/primitives";
import { useResource } from "@/hooks/useResource";
import { DayCalendar } from "@/components/reports/DayCalendar";
import { errorMessage } from "@/redux/axios";
import { queryFor } from "@/utils/api";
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
  const [reviewed, setReviewed] = useState(employee.review?.reviewed ?? false);
  const [note, setNote] = useState(employee.review?.note ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const resource = useResource(
    (signal) =>
      reportApi.days(
        employee.employee_code,
        queryFor("/api/reports/employees/{employee_code}/days", scope),
        signal,
      ),
    employee.employee_code + JSON.stringify(scope),
  );
  return (
    <Modal
      open
      onOpenChange={(open) => {
        if (!open && !busy) close();
      }}
      title={employee.employee_name}
      description={`${employee.employee_code} · ${employee.manager_name} · ${scope.date_from} to ${scope.date_to}`}
    >
      <div className="employee-dialog-content">
        <h3 className="mb-4 flex items-center gap-2 font-semibold">
          <CalendarDays size={17} className="text-primary" />
          Day-by-day attendance
        </h3>
        {resource.loading ? (
          <Loading />
        ) : resource.error ? (
          <ErrorNotice error={resource.error} retry={resource.refresh} />
        ) : (
          resource.data && <DayCalendar days={resource.data.data.days} />
        )}
        {scope.report_id && (
          <div className="employee-review">
            <h3 className="mb-2 font-semibold">HR review</h3>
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
                    { reviewed, note },
                  );
                  onReviewed();
                  showToast(response.message);
                  close();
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
                  className="size-4 accent-primary"
                  checked={reviewed}
                  onChange={(e) => setReviewed(e.target.checked)}
                />
                Mark this employee as reviewed
              </label>
              <Field
                label="Review note"
                hint="Optional. Add context for missed days or your HR decision."
              >
                <textarea
                  maxLength={2000}
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                  placeholder="e.g. Client visit confirmed by the reporting manager"
                />
              </Field>
              {error && <ErrorNotice error={error} />}
              <Button type="submit" busy={busy}>
                <CheckCircle2 size={16} />
                Save review
              </Button>
            </form>
          </div>
        )}
      </div>
    </Modal>
  );
}
