import { useState } from "react";
import { Plus } from "lucide-react";
import { holidayApi } from "@/components/holidays/Holidaysapi";
import { Button } from "@/components/ui/button";
import { Modal } from "@/components/ui/dialog";
import {
  ErrorNotice,
  Field,
  Input,
  PageTitle,
} from "@/components/ui/primitives";
import { RecordDetails } from "@/components/ui/data";
import { ResourceList } from "@/components/ui/resourceList";
import { errorMessage } from "@/redux/axios";
import { showToast } from "@/utils/toast";
import type { Schema } from "@/types/contracts";

export default function Holidays() {
  const [open, setOpen] = useState(false);
  const [remove, setRemove] = useState<Schema<"HolidayData"> | null>(null);
  const [date, setDate] = useState("");
  const [description, setDescription] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [revision, setRevision] = useState(0);
  return (
    <>
      <PageTitle
        title="Holidays"
        description="Office holidays are excluded from expected attendance days. Live reports use the latest holiday calendar."
        action={
          <Button
            onClick={() => {
              setError("");
              setOpen(true);
            }}
          >
            <Plus className="size-4" />
            Add holiday
          </Button>
        }
      />
      <ResourceList
        path="/api/holidays"
        namespace="holidays"
        title="Holiday calendar"
        loader={holidayApi.list}
        revision={revision}
        select={(response) => ({ ...response, rows: response.data })}
        columns={[
          { key: "holiday_date", title: "Date" },
          { key: "description", title: "Holiday" },
          { key: "created_at" },
        ]}
        rowKey={(row) => row.holiday_id}
        actions={(row) => (
          <Button
            variant="ghost"
            onClick={() => {
              setError("");
              setRemove(row);
            }}
          >
            Remove
          </Button>
        )}
      />
      <Modal
        open={open}
        onOpenChange={(value) => {
          if (!busy) setOpen(value);
        }}
        title="Add an office holiday"
        description="The date will be excluded from live attendance calculations."
      >
        <form
          className="space-y-5"
          onSubmit={async (event) => {
            event.preventDefault();
            setBusy(true);
            setError("");
            try {
              const response = await holidayApi.create({
                holiday_date: date,
                description: description.trim(),
              });
              setOpen(false);
              setDate("");
              setDescription("");
              setRevision((value) => value + 1);
              showToast(response.message);
            } catch (reason) {
              setError(errorMessage(reason));
            } finally {
              setBusy(false);
            }
          }}
        >
          <Field label="Date">
            <Input
              type="date"
              required
              value={date}
              onChange={(event) => setDate(event.target.value)}
            />
          </Field>
          <Field label="Holiday name">
            <Input
              required
              minLength={1}
              maxLength={200}
              value={description}
              onChange={(event) => setDescription(event.target.value)}
            />
          </Field>
          {error && <ErrorNotice error={error} />}
          <Button type="submit" busy={busy}>
            Add holiday
          </Button>
        </form>
      </Modal>
      <Modal
        open={Boolean(remove)}
        onOpenChange={(value) => {
          if (!value && !busy) setRemove(null);
        }}
        title="Remove this holiday?"
        description="Live reports will count this date according to the employee’s office schedule. Saved reports keep their snapshot."
      >
        {remove && (
          <div className="space-y-5">
            <RecordDetails value={remove} />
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
                  setRevision((value) => value + 1);
                  showToast("Holiday removed");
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
    </>
  );
}
