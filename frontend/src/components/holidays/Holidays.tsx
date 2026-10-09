import { useState } from "react";
import { CalendarDays, Plus, Trash2 } from "lucide-react";
import { holidayApi } from "@/components/holidays/Holidaysapi";
import { Button } from "@/components/ui/button";
import { Modal } from "@/components/ui/dialog";
import { ErrorNotice, Field, Input } from "@/components/ui/primitives";
import { ResourceList } from "@/components/ui/resourceList";
import { DatePicker } from "@/components/ui/DatePicker";
import { errorMessage } from "@/redux/axios";
import { showToast } from "@/utils/toast";
import type { Schema } from "@/types/contracts";

export default function Holidays({
  onChanged,
  revision = 0,
}: {
  onChanged: () => void;
  revision?: number;
}) {
  const [remove, setRemove] = useState<Schema<"HolidayData"> | null>(null);
  const [date, setDate] = useState("");
  const [name, setName] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  return (
    <section id="holidays" className="panel holiday-panel">
      <div className="panel-heading">
        <div>
          <h2 className="flex items-center gap-2">
            <CalendarDays size={18} className="text-primary" /> Holiday calendar
          </h2>
          <p>A day off for your team. Excluded from expected office days.</p>
        </div>
        <span className="small-label">Applies to new reports</span>
      </div>
      <div className="holiday-content">
        <form
          className="holiday-form"
          onSubmit={async (event) => {
            event.preventDefault();
            setBusy(true);
            setError("");
            try {
              const response = await holidayApi.create({
                holiday_date: date,
                description: name.trim(),
              });
              showToast(response.message);
              setDate("");
              setName("");
              onChanged();
            } catch (reason) {
              setError(errorMessage(reason));
            } finally {
              setBusy(false);
            }
          }}
        >
          <Field label="Holiday date">
            <DatePicker
              ariaLabel="Holiday date"
              required
              value={date}
              onChange={setDate}
            />
          </Field>
          <Field label="Holiday name">
            <Input
              placeholder="e.g. Diwali"
              required
              minLength={1}
              maxLength={200}
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
          </Field>
          <Button type="submit" variant="secondary" busy={busy}>
            <Plus size={16} /> Add holiday
          </Button>
        </form>
        {error && !remove && (
          <div className="mt-4">
            <ErrorNotice error={error} />
          </div>
        )}
        <div className="embedded-list holiday-list">
          <ResourceList
            path="/api/holidays"
            namespace="holidays"
            title="Office holidays"
            loader={holidayApi.list}
            revision={revision}
            initial={{
              limit: "5",
              sort_by: "holiday_date",
              sort_order: "a_to_z",
            }}
            select={(response) => ({ ...response, rows: response.data })}
            columns={[
              {
                key: "holiday_date",
                title: "Date",
                render: (row) =>
                  new Date(`${row.holiday_date}T00:00:00`).toLocaleDateString(
                    "en-IN",
                    { day: "numeric", month: "short", year: "numeric" },
                  ),
              },
              { key: "description", title: "Holiday" },
            ]}
            rowKey={(row) => row.holiday_id}
            actions={(row) => (
              <Button
                variant="ghost"
                aria-label={`Remove ${row.description}`}
                onClick={() => {
                  setError("");
                  setRemove(row);
                }}
              >
                <Trash2 size={15} />
              </Button>
            )}
          />
        </div>
      </div>
      <Modal
        open={Boolean(remove)}
        onOpenChange={(value) => {
          if (!value && !busy) {
            setRemove(null);
            setError("");
          }
        }}
        title="Remove this holiday?"
        description="New reports will count this date according to the employee’s schedule. Saved reports keep their original attendance."
      >
        {remove && (
          <div className="space-y-5">
            <p className="text-lg font-medium">
              {remove.description}{" "}
              <span className="text-sm text-muted-foreground">
                · {remove.holiday_date}
              </span>
            </p>
            {error && <ErrorNotice error={error} />}
            <Button
              variant="danger"
              busy={busy}
              onClick={async () => {
                setBusy(true);
                setError("");
                try {
                  await holidayApi.remove(remove.holiday_id);
                  setRemove(null);
                  showToast("Holiday removed");
                  onChanged();
                } catch (reason) {
                  setError(errorMessage(reason));
                } finally {
                  setBusy(false);
                }
              }}
            >
              Remove holiday
            </Button>
          </div>
        )}
      </Modal>
    </section>
  );
}
