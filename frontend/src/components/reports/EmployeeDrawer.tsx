import { useState } from "react";
import { CalendarDays, CheckCircle2, MessageSquareText } from "lucide-react";
import { reportApi } from "@/components/reports/Reportsapi";
import { DayCalendar } from "@/components/reports/DayCalendar";
import { RemarkDecisionDialog } from "@/components/remarks/RemarkDecisionDialog";
import {
  CATEGORY_LABELS,
  REVIEW_LABELS,
  rosterMonthOf,
} from "@/components/remarks/remarkLabels";
import { Button } from "@/components/ui/button";
import { Drawer } from "@/components/ui/dialog";
import { ErrorNotice, Field, Loading } from "@/components/ui/primitives";
import { useResource } from "@/hooks/useResource";
import { errorMessage } from "@/redux/axios";
import { queryFor } from "@/utils/api";
import { showToast } from "@/utils/toast";
import type { FilterValues, Schema } from "@/types/contracts";

const shortDate = (value: string) =>
  new Date(`${value}T00:00:00`).toLocaleDateString("en-IN", {
    weekday: "short",
    day: "numeric",
    month: "short",
  });

export function EmployeeDrawer({
  employee,
  scope,
  close,
  onChanged,
}: {
  employee: Schema<"ReportEmployeeItem">;
  scope: FilterValues;
  close: () => void;
  onChanged: () => void;
}) {
  const [reviewed, setReviewed] = useState(employee.review?.reviewed ?? false);
  const [note, setNote] = useState(employee.review?.note ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [deciding, setDeciding] = useState(false);
  const resource = useResource(
    (signal) =>
      reportApi.days(
        employee.employee_code,
        queryFor("/api/reports/employees/{employee_code}/days", scope),
        signal,
      ),
    employee.employee_code + JSON.stringify(scope),
  );
  const days = resource.data?.data.days ?? [];
  const excused = days.filter((day) => day.excuse);
  const attributes = [
    ["Leader", employee.leader],
    ["Department", employee.department],
    ["Category", employee.category],
    ["BU", employee.business_unit],
    ["Level", employee.level],
    ["Office", employee.office_location],
  ].filter(([, value]) => value);
  const dayCount = (status: (typeof days)[number]["status"]) =>
    days.filter((day) => day.status === status).length;
  // Day types the calendar shows that the attendance numbers above do not cover.
  const dayTypes = [
    ["Off days", dayCount("not_scheduled")],
    ["Weekends", dayCount("weekend")],
    ["Holidays", dayCount("holiday")],
    ["Extra days", dayCount("unrostered_present")],
  ].filter(([, count]) => count);
  const stats = [
    ["Rostered", employee.scheduled_days],
    ["Present", employee.recorded_days],
    ["Absent", employee.missed_days],
    ["Excused", employee.excused_days],
    [
      "Compliance",
      employee.compliance === null ? "—" : `${employee.compliance.toFixed(1)}%`,
    ],
    ...dayTypes,
  ];
  return (
    <Drawer
      open
      onOpenChange={(open) => {
        if (!open && !busy) close();
      }}
      title={employee.employee_name}
      description={`${employee.employee_code} · ${
        employee.on_roster ? employee.manager_name : "Not on the roster"
      } · ${scope.date_from} to ${scope.date_to}`}
    >
      <section className="drawer-section">
        <h3>
          <CalendarDays size={15} className="text-primary" /> Day by day
        </h3>
        {employee.on_roster ? (
          <dl className="kpi-strip drawer-kpis">
            {stats.map(([name, value]) => (
              <div className="kpi" key={String(name)}>
                <dt title={String(name)}>{name}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
        ) : (
          <p className="drawer-note">
            This code has {employee.swipe_days} days of swipes but no row on
            the roster, so it counts toward nobody's compliance.
          </p>
        )}
        {resource.loading ? (
          <Loading rows={9} />
        ) : resource.error ? (
          <ErrorNotice error={resource.error} retry={resource.refresh} />
        ) : (
          <DayCalendar days={days} />
        )}
      </section>
      {attributes.length > 0 && (
        <section className="drawer-section">
          <h3>Details</h3>
          <dl className="drawer-attributes">
            {attributes.map(([name, value]) => (
              <div key={name}>
                <dt>{name}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
        </section>
      )}
      {employee.remark && (
        <section className="drawer-section">
          <h3>
            <MessageSquareText size={15} className="text-primary" /> Remark
          </h3>
          <blockquote className="remark-quote">{employee.remark}</blockquote>
          <p className="drawer-note">
            {employee.review_reason
              ? `${REVIEW_LABELS[employee.review_reason]}. No days are excused until HR decides.`
              : employee.remark_category
                ? `Read as ${CATEGORY_LABELS[employee.remark_category]}${
                    employee.remark_keyword
                      ? `, keyword “${employee.remark_keyword}”`
                      : ", decided by HR"
                  }.`
                : ""}
          </p>
          {!scope.report_id && (
            <Button variant="secondary" onClick={() => setDeciding(true)}>
              Decide this remark
            </Button>
          )}
        </section>
      )}
      {excused.length > 0 && (
        <section className="drawer-section">
          <h3>Excused days</h3>
          <ul className="excused-list">
            {excused.map((day) => (
              <li key={day.date}>
                <strong>{shortDate(day.date)}</strong>
                <span>
                  {CATEGORY_LABELS[day.excuse!.category]}
                  {day.excuse!.overridden
                    ? ", decided by HR"
                    : `, keyword “${day.excuse!.keyword}”`}
                </span>
                <small>{day.excuse!.remark}</small>
              </li>
            ))}
          </ul>
        </section>
      )}
      {scope.report_id && employee.on_roster && (
        <>
          {(employee.action_taken || employee.action_remarks) && (
            <section className="drawer-section">
              <h3>Manager action</h3>
              {employee.action_taken && <p>{employee.action_taken}</p>}
              {employee.action_remarks && (
                <p className="drawer-note">{employee.action_remarks}</p>
              )}
            </section>
          )}
          <section className="drawer-section">
            <h3>HR review</h3>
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
                  onChanged();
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
                  onChange={(event) => setReviewed(event.target.checked)}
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
                  onChange={(event) => setNote(event.target.value)}
                  placeholder="e.g. Client visit confirmed by the reporting manager"
                />
              </Field>
              {error && <ErrorNotice error={error} />}
              <Button type="submit" busy={busy}>
                <CheckCircle2 size={16} /> Save review
              </Button>
            </form>
          </section>
        </>
      )}
      {deciding && employee.remark && (
        <RemarkDecisionDialog
          employeeCode={employee.employee_code}
          employeeName={employee.employee_name}
          remark={employee.remark}
          rosterMonth={rosterMonthOf(scope.date_from)}
          initialCategory={employee.remark_category}
          close={() => setDeciding(false)}
          onSaved={() => {
            onChanged();
            close();
          }}
        />
      )}
    </Drawer>
  );
}
