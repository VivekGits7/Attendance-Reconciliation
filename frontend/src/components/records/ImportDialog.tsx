import { useEffect, useRef, useState } from "react";
import {
  LoaderCircle,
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
import { ImportPreview } from "@/components/records/ImportPreview";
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
  const [checking, setChecking] = useState(false);
  const [saving, setSaving] = useState(false);
  const request = useRef(0);
  const busy = checking || saving;
  const ready = Boolean(file) && (kind !== "roster" || Boolean(effective));
  const unchanged =
    preview?.kind === "punches" &&
    preview.data.duplicate_file &&
    preview.data.error_count === 0 &&
    preview.data.to_add === 0 &&
    preview.data.to_update === 0;
  const approvable = preview
    ? preview.kind === "roster"
      ? preview.data.can_save
      : preview.data.can_import
    : false;
  const body = () => {
    const form = new FormData();
    if (file) form.append("file", file);
    if (kind === "roster") form.append("effective_from", effective);
    return form;
  };
  const runPreview = async () => {
    const current = ++request.current;
    setPreview(undefined);
    setError("");
    if (!ready) {
      setChecking(false);
      return;
    }
    setChecking(true);
    try {
      const next: Preview =
        kind === "roster"
          ? { kind, data: (await rosterApi.preview(body())).data }
          : { kind, data: (await punchApi.preview(body())).data };
      if (current === request.current) setPreview(next);
    } catch (reason) {
      if (current === request.current) setError(errorMessage(reason));
    } finally {
      if (current === request.current) setChecking(false);
    }
  };
  useEffect(() => {
    void runPreview();
  }, [file, effective]);
  const approve = async () => {
    setSaving(true);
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
      setSaving(false);
    }
  };
  const action = !file
    ? { label: "Choose a file to continue", disabled: true }
    : kind === "roster" && !effective
      ? { label: "Pick the effective date to continue", disabled: true }
      : checking
        ? { label: "Checking your file…", disabled: true }
        : !preview
          ? { label: "Check the file again", disabled: false, run: runPreview }
          : unchanged
            ? { label: "Close, nothing to import", disabled: false, run: close }
            : !approvable
              ? { label: "Fix the errors to continue", disabled: true }
              : {
                  label:
                    kind === "roster"
                      ? "Approve & save roster"
                      : "Approve & import records",
                  disabled: false,
                  run: approve,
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
      description="Check the preview, then approve the import. Nothing changes until you approve."
    >
      <div className="mx-auto max-w-2xl space-y-5">
        <div className="space-y-5">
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
            disabled={saving}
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
                disabled={saving}
                value={effective}
                onChange={(value) => {
                  setEffective(value);
                  setPreview(undefined);
                }}
              />
            </Field>
          )}
        </div>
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
            </div>
            {unchanged && (
              <p className="text-sm text-muted-foreground">
                This file already matches the saved records. No changes are
                needed.
              </p>
            )}
            {preview.kind === "roster" ? (
              <ImportPreview kind="roster" data={preview.data} />
            ) : (
              <ImportPreview kind="punches" data={preview.data} />
            )}
          </div>
        )}
        {checking && (
          <p className="flex items-center gap-2 text-sm text-muted-foreground">
            <LoaderCircle size={15} className="animate-spin" /> Checking your
            file…
          </p>
        )}
        <div className="flex flex-wrap items-center gap-3 border-t border-border pt-5">
          <Button
            busy={saving}
            disabled={action.disabled || saving}
            onClick={() => void action.run?.()}
          >
            {action.run === approve && <CheckCircle2 size={16} />}
            {action.label}
          </Button>
          <span className="flex items-center gap-2 text-xs text-muted-foreground">
            <Upload size={13} /> Your source records change only after you
            approve.
          </span>
        </div>
      </div>
    </Modal>
  );
}
