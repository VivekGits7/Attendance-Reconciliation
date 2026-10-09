import { useEffect, useRef, useState } from "react";
import {
  FileSpreadsheet,
  Upload,
  CheckCircle2,
  Users,
  Fingerprint,
} from "lucide-react";
import { rosterApi } from "@/components/roster/Rosterapi";
import { punchApi } from "@/components/punches/Punchesapi";
import { Modal } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Badge, ErrorNotice, Field } from "@/components/ui/primitives";
import { DatePicker } from "@/components/ui/DatePicker";
import { FileDrop } from "@/components/records/FileDrop";
import { reportApi } from "@/components/reports/Reportsapi";
import {
  IMPORT_SOURCES,
  type ImportKind,
} from "@/components/records/importSources";
import { RecordDetails } from "@/components/ui/data";
import { errorMessage } from "@/redux/axios";
import { showToast } from "@/utils/toast";
import type { Schema } from "@/types/contracts";

type Preview =
  | { kind: "roster"; data: Schema<"RosterPreviewData"> }
  | { kind: "punches"; data: Schema<"PunchPreviewData"> };
export function ImportDialog({
  kind,
  initialFile,
  initialEffective = "",
  close,
  onImported,
}: {
  kind: ImportKind;
  initialFile?: File;
  initialEffective?: string;
  close: () => void;
  onImported: () => void;
}) {
  const [file, setFile] = useState<File | undefined>(initialFile);
  const [effective, setEffective] = useState(initialEffective);
  const [preview, setPreview] = useState<Preview>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const unchanged =
    preview?.kind === "punches" &&
    preview.data.duplicate_file &&
    preview.data.error_count === 0 &&
    preview.data.to_add === 0 &&
    preview.data.to_update === 0;
  const body = () => {
    const form = new FormData();
    if (file) form.append("file", file);
    if (kind === "roster") form.append("effective_from", effective);
    return form;
  };
  const runPreview = async () => {
    if (!file || (kind === "roster" && !effective)) return;
    setBusy(true);
    setError("");
    setPreview(undefined);
    try {
      if (kind === "roster")
        setPreview({ kind, data: (await rosterApi.preview(body())).data });
      else setPreview({ kind, data: (await punchApi.preview(body())).data });
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setBusy(false);
    }
  };
  const autoPreviewed = useRef(false);
  useEffect(() => {
    if (autoPreviewed.current) return;
    autoPreviewed.current = true;
    void runPreview();
  }, []);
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
      description="Check the preview, then approve the import. Nothing changes until you approve."
    >
      <div className="mx-auto max-w-2xl space-y-5">
        <form
          className="space-y-5"
          onSubmit={(event) => {
            event.preventDefault();
            void runPreview();
          }}
        >
          <FileDrop
            compact
            title={IMPORT_SOURCES[kind].title}
            description={IMPORT_SOURCES[kind].description}
            onDownloadTemplate={() => reportApi.template(kind)}
            icon={
              kind === "roster" ? (
                <Users size={20} />
              ) : (
                <Fingerprint size={20} />
              )
            }
            file={file}
            disabled={busy}
            onFile={(picked) => {
              setFile(picked);
              setPreview(undefined);
              setError("");
            }}
          />
          {kind === "roster" && (
            <Field
              label="Effective from"
              hint="The first date this roster should apply to attendance reports."
            >
              <DatePicker
                ariaLabel="Effective date"
                required
                disabled={busy}
                value={effective}
                onChange={(value) => {
                  setEffective(value);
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
                  unchanged ||
                  (preview.kind === "roster"
                    ? preview.data.can_save
                    : preview.data.can_import)
                    ? "good"
                    : "warning"
                }
              >
                {unchanged
                  ? "Already up to date"
                  : (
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
                  : `${preview.data.source_rows} rows · ${preview.data.to_add} new days · ${preview.data.to_update} updates · ${preview.data.to_skip} duplicates skipped`}
              </span>
            </div>
            {unchanged && (
              <p className="text-sm text-muted-foreground">
                This file already matches the saved records. No changes are
                needed.
              </p>
            )}
            {preview.kind === "punches" && preview.data.to_update > 0 && (
              <p className="rounded-lg bg-[var(--amber-soft)] p-4 text-sm">
                Approving this import replaces punch times for{" "}
                {preview.data.to_update} existing attendance records. Check the
                saved and incoming times in the preview below. Records outside
                this file stay unchanged.
              </p>
            )}
            <details
              open={
                unchanged
                  ? false
                  : preview.kind === "punches" && preview.data.to_update > 0
                    ? true
                    : !(preview.kind === "roster"
                        ? preview.data.can_save
                        : preview.data.can_import)
              }
            >
              <summary className="min-h-11 text-sm font-medium">
                Preview details, changes & issues
              </summary>
              <RecordDetails
                value={
                  preview.kind === "punches"
                    ? Object.fromEntries(
                        Object.entries(preview.data).map(([key, value]) => [
                          key === "conflicts" ? "pending_updates" : key,
                          value,
                        ]),
                      )
                    : preview.data
                }
              />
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
