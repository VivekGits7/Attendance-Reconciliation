import { useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import { holidayApi } from "@/components/holidays/Holidaysapi";
import { Button } from "@/components/ui/button";
import { Modal } from "@/components/ui/dialog";
import { InfoTip } from "@/components/ui/InfoTip";
import { ErrorNotice, Input } from "@/components/ui/primitives";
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
    <section id="holidays" className="panel">
      <div className="panel-heading">
        <h2 className="flex items-center gap-0.5">
          Holidays
          <InfoTip
            label="Holidays"
            means="Dates left out of every rostered day count, so nobody is marked absent on them."
            use="Add festivals and office closures before you trust a month's compliance."
          />
        </h2>
        <p>New reports skip these dates. Saved reports stay as they are.</p>
      </div>
      <div className="panel-body resource-list">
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
          <label>
            Holiday date
            <DatePicker
              ariaLabel="Holiday date"
              required
              value={date}
              onChange={setDate}
            />
          </label>
          <label>
            Holiday name
            <Input
              placeholder="e.g. Diwali"
              required
              minLength={1}
              maxLength={200}
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
          </label>
          <Button type="submit" variant="secondary" busy={busy}>
            <Plus size={16} /> Add holiday
          </Button>
        </form>
        {error && !remove && <ErrorNotice error={error} />}
        <ResourceList
          path="/api/holidays"
          namespace="holidays"
          loader={holidayApi.list}
          revision={revision}
          initial={{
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
      <Modal
        size="sm"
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
          <div className="space-y-3">
            <p className="text-sm font-medium">
              {remove.description}{" "}
              <span className="text-xs font-normal text-muted-foreground">
                · {remove.holiday_date}
              </span>
            </p>
            {error && <ErrorNotice error={error} />}
            <div className="dialog-actions">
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
          </div>
        )}
      </Modal>
    </section>
  );
}
