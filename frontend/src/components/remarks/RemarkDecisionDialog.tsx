import { useState } from "react";
import { Check } from "lucide-react";
import { remarkApi } from "@/components/remarks/Remarksapi";
import {
  CATEGORY_LABELS,
  DECISION_OPTIONS,
} from "@/components/remarks/remarkLabels";
import { Button } from "@/components/ui/button";
import { Modal } from "@/components/ui/dialog";
import { Dropdown } from "@/components/ui/Dropdown";
import { ErrorNotice, Field } from "@/components/ui/primitives";
import { errorMessage } from "@/redux/axios";
import { cn } from "@/utils/cn";
import { showToast } from "@/utils/toast";
import type { Schema } from "@/types/contracts";

const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

export function RemarkDecisionDialog({
  employeeCode,
  employeeName,
  remark,
  rosterMonth,
  initialCategory,
  initialDates,
  close,
  onSaved,
}: {
  employeeCode: string;
  employeeName: string;
  remark: string;
  rosterMonth: string;
  initialCategory?: Schema<"RemarkCategory"> | null;
  initialDates?: string[];
  close: () => void;
  onSaved: () => void;
}) {
  const [category, setCategory] = useState<Schema<"RemarkCategory">>(
    initialCategory && initialCategory !== "flag_only"
      ? initialCategory
      : "leave",
  );
  const [dates, setDates] = useState<string[]>(initialDates ?? []);
  const [wholeMonth, setWholeMonth] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const first = new Date(`${rosterMonth}T00:00:00`);
  const daysInMonth = new Date(
    first.getFullYear(),
    first.getMonth() + 1,
    0,
  ).getDate();
  const offset = (first.getDay() + 6) % 7;
  const prefix = rosterMonth.slice(0, 8);
  const monthDays = Array.from(
    { length: daysInMonth },
    (_, index) => `${prefix}${String(index + 1).padStart(2, "0")}`,
  );
  const excuses = category !== "not_excused";
  const toggle = (day: string) =>
    setDates((current) =>
      current.includes(day)
        ? current.filter((item) => item !== day)
        : [...current, day].sort(),
    );
  const validDates = dates.filter((day) => day.startsWith(prefix));
  const ready = !excuses || wholeMonth || validDates.length > 0;
  return (
    <Modal
      open
      onOpenChange={(open) => {
        if (!open && !busy) close();
      }}
      title="Decide this remark"
      description={`${employeeName} · ${employeeCode} · ${first.toLocaleDateString(
        "en-IN",
        { month: "long", year: "numeric" },
      )}`}
    >
      <form
        className="space-y-3"
        onSubmit={async (event) => {
          event.preventDefault();
          setBusy(true);
          setError("");
          try {
            const response = await remarkApi.saveOverride({
              roster_month: rosterMonth,
              employee_code: employeeCode,
              category,
              excused_dates:
                excuses && !wholeMonth ? validDates : null,
            });
            showToast(response.message);
            onSaved();
            close();
          } catch (reason) {
            setError(errorMessage(reason));
          } finally {
            setBusy(false);
          }
        }}
      >
        <blockquote className="remark-quote">{remark}</blockquote>
        <Field label="Decision">
          <Dropdown
            ariaLabel="Decision"
            value={category}
            onChange={(value) =>
              setCategory(value as Schema<"RemarkCategory">)
            }
            options={DECISION_OPTIONS}
          />
        </Field>
        {excuses ? (
          <fieldset className="space-y-2">
            <legend className="text-xs font-medium">Days to excuse</legend>
            <label className="flex min-h-7 items-center gap-2 text-xs max-md:min-h-11">
              <input
                type="checkbox"
                className="size-3.5 accent-primary"
                checked={wholeMonth}
                onChange={(event) => setWholeMonth(event.target.checked)}
              />
              The whole month
            </label>
            {!wholeMonth && (
              <div className="date-pick-grid">
                {WEEKDAYS.map((weekday) => (
                  <span key={weekday} className="day-weekday" aria-hidden>
                    {weekday}
                  </span>
                ))}
                {Array.from({ length: offset }, (_, index) => (
                  <span key={`blank-${index}`} aria-hidden />
                ))}
                {monthDays.map((day) => (
                  <button
                    key={day}
                    type="button"
                    aria-pressed={validDates.includes(day)}
                    aria-label={new Date(`${day}T00:00:00`).toLocaleDateString(
                      "en-IN",
                      { weekday: "long", day: "numeric", month: "long" },
                    )}
                    className={cn(validDates.includes(day) && "active")}
                    onClick={() => toggle(day)}
                  >
                    {Number(day.slice(8))}
                  </button>
                ))}
              </div>
            )}
          </fieldset>
        ) : (
          <p className="text-xs leading-5 text-muted-foreground">
            {CATEGORY_LABELS.not_excused} keeps every rostered day in the
            reconciliation.
          </p>
        )}
        <p className="text-xs leading-5 text-muted-foreground">
          This applies to new reports. It stops applying if the remark changes
          in a later roster upload.
        </p>
        {error && <ErrorNotice error={error} />}
        <div className="dialog-actions">
          <Button type="submit" busy={busy} disabled={!ready}>
            <Check size={14} /> Save decision
          </Button>
        </div>
      </form>
    </Modal>
  );
}
