import { useState } from "react";
import { FileSpreadsheet, Upload, CheckCircle2 } from "lucide-react";
import { rosterApi } from "@/components/roster/Rosterapi";
import { punchApi } from "@/components/punches/Punchesapi";
import { Modal } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Badge, ErrorNotice, Field, Input } from "@/components/ui/primitives";
import { RecordDetails } from "@/components/ui/data";
import { errorMessage } from "@/redux/axios";
import { showToast } from "@/utils/toast";
import type { Schema } from "@/types/contracts";

type Preview =
  | { kind: "roster"; data: Schema<"RosterPreviewData"> }
  | { kind: "punches"; data: Schema<"PunchPreviewData"> };
export function ImportDialog({
  kind,
  close,
  onImported,
}: {
  kind: "roster" | "punches";
  close: () => void;
  onImported: () => void;
}) {
  const [file, setFile] = useState<File>();
  const [effective, setEffective] = useState("");
  const [preview, setPreview] = useState<Preview>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const body = () => {
    const form = new FormData();
    if (file) form.append("file", file);
    if (kind === "roster") form.append("effective_from", effective);
    return form;
  };
  return (
    <Modal
      open
      onOpenChange={(open) => {
        if (!open && !busy) close();
      }}
      title={
        kind === "roster"
          ? "Update employee roster"
          : "Import access-card records"
      }
      description="Choose a spreadsheet, check the preview, then approve the import."
    >
      <div className="mx-auto max-w-2xl space-y-5">
        <form
          className="space-y-5"
          onSubmit={async (event) => {
            event.preventDefault();
            if (!file) return;
            setBusy(true);
            setError("");
            setPreview(undefined);
            try {
              if (kind === "roster")
                setPreview({
                  kind,
                  data: (await rosterApi.preview(body())).data,
                });
              else
                setPreview({
                  kind,
                  data: (await punchApi.preview(body())).data,
                });
            } catch (reason) {
              setError(errorMessage(reason));
            } finally {
              setBusy(false);
            }
          }}
        >
          <label className="import-file">
            <FileSpreadsheet size={30} />
            <strong>{file?.name ?? "Choose your spreadsheet"}</strong>
            <span>Excel or CSV · Preview before saving</span>
            <input
              type="file"
              required
              accept=".xlsx,.csv"
              disabled={busy}
              onChange={(event) => {
                setFile(event.target.files?.[0]);
                setPreview(undefined);
                setError("");
              }}
            />
          </label>
          {kind === "roster" && (
            <Field
              label="Effective from"
              hint="The first date this roster should apply to attendance reports."
            >
              <Input
                type="date"
                required
                disabled={busy}
                value={effective}
                onChange={(e) => {
                  setEffective(e.target.value);
                  setPreview(undefined);
                }}
              />
            </Field>
          )}
          <Button
            type="submit"
            variant="secondary"
            disabled={!file}
            busy={busy}
          >
            <FileSpreadsheet size={16} /> Preview{" "}
            {kind === "roster" ? "roster" : "records"}
          </Button>
        </form>
        {error && <ErrorNotice error={error} />}
        {preview && (
          <div className="space-y-4 border-t border-border pt-5">
            <div className="flex flex-wrap items-center gap-2">
              <Badge
                tone={
                  (
                    preview.kind === "roster"
                      ? preview.data.can_save
                      : preview.data.can_import
                  )
                    ? "good"
                    : "warning"
                }
              >
                {(
                  preview.kind === "roster"
                    ? preview.data.can_save
                    : preview.data.can_import
                )
                  ? "Ready for your approval"
                  : "Check the issues below"}
              </Badge>
              <span className="text-sm text-muted-foreground">
                {preview.kind === "roster"
                  ? `${preview.data.employee_count} employees · ${preview.data.manager_count} managers`
                  : `${preview.data.source_rows} rows · ${preview.data.to_add} new days · ${preview.data.to_skip} duplicates skipped`}
              </span>
            </div>
            <details
              open={
                !(preview.kind === "roster"
                  ? preview.data.can_save
                  : preview.data.can_import)
              }
            >
              <summary className="min-h-11 text-sm font-medium">
                Preview details, changes & issues
              </summary>
              <RecordDetails value={preview.data} />
            </details>
            <Button
              busy={busy}
              disabled={
                !(preview.kind === "roster"
                  ? preview.data.can_save
                  : preview.data.can_import)
              }
              onClick={async () => {
                setBusy(true);
                setError("");
                try {
                  const result =
                    kind === "roster"
                      ? await rosterApi.save(body())
                      : await punchApi.import(body());
                  showToast(result.message);
                  onImported();
                  close();
                } catch (reason) {
                  setError(errorMessage(reason));
                } finally {
                  setBusy(false);
                }
              }}
            >
              <CheckCircle2 size={16} /> Approve &{" "}
              {kind === "roster" ? "save roster" : "import records"}
            </Button>
          </div>
        )}
        <p className="flex items-center gap-2 text-xs text-muted-foreground">
          <Upload size={13} /> Your source records change only after you
          approve.
        </p>
      </div>
    </Modal>
  );
}
