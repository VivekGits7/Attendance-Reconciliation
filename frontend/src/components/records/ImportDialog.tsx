import { useEffect, useRef, useState } from "react";
import { LoaderCircle, CheckCircle2 } from "lucide-react";
import { rosterApi } from "@/components/roster/Rosterapi";
import { punchApi } from "@/components/punches/Punchesapi";
import { Modal } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { ErrorNotice, Field } from "@/components/ui/primitives";
import { DatePicker } from "@/components/ui/DatePicker";
import { FileDrop } from "@/components/records/FileDrop";
import { reportApi } from "@/components/reports/Reportsapi";
import { ImportPreview } from "@/components/records/ImportPreview";
import { errorMessage } from "@/redux/axios";
import { showToast } from "@/utils/toast";
import type { Schema } from "@/types/contracts";

export type ImportKind = "roster" | "punches";

type Preview =
  | { kind: "roster"; data: Schema<"RosterPreviewData"> }
  | { kind: "punches"; data: Schema<"PunchPreviewData"> };
export function ImportDialog({
  kind,
  close,
  onImported,
}: {
  kind: ImportKind;
  close: () => void;
  onImported: () => void;
}) {
  const [file, setFile] = useState<File>();
  const [effective, setEffective] = useState("");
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
  const saveLabel =
    kind === "roster" ? "Approve and save roster" : "Approve and save swipes";
  const action = !file
    ? { hint: "Choose a file to continue", label: saveLabel, disabled: true }
    : kind === "roster" && !effective
      ? {
          hint: "Pick the effective date to continue",
          label: saveLabel,
          disabled: true,
        }
      : checking
        ? { hint: "Checking your file…", label: saveLabel, disabled: true }
        : !preview
          ? {
              hint: "",
              label: "Check the file again",
              disabled: false,
              run: runPreview,
            }
          : unchanged
            ? {
                hint: "Already up to date. This file matches the saved records.",
                label: "Close",
                disabled: false,
                run: close,
              }
            : !approvable
              ? {
                  hint: "Fix the errors to continue",
                  label: saveLabel,
                  disabled: true,
                }
              : {
                  hint: "Ready for your approval",
                  label: saveLabel,
                  disabled: false,
                  run: approve,
                };
  return (
    <Modal
      open
      size={preview ? "lg" : "md"}
      onOpenChange={(open) => {
        if (!open && !busy) close();
      }}
      title={kind === "roster" ? "Upload roster" : "Upload swipes"}
      description="Check the preview, then approve. Nothing changes until you approve."
    >
      <div className="import-dialog">
        <div className="import-scroll">
          <div className="import-source">
            {kind === "roster" && (
              <Field label="Effective from">
                <DatePicker
                  ariaLabel="Effective date"
                  placeholder="First day it applies"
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
            <FileDrop
              onDownloadTemplate={() => reportApi.template(kind)}
              file={file}
              disabled={saving}
              onFile={(picked) => {
                setFile(picked);
                setPreview(undefined);
                setError("");
              }}
            />
          </div>
          {error && <ErrorNotice error={error} />}
          {preview &&
            (preview.kind === "roster" ? (
              <ImportPreview kind="roster" data={preview.data} />
            ) : (
              <ImportPreview kind="punches" data={preview.data} />
            ))}
        </div>
        <div className="dialog-actions">
          <p aria-live="polite">
            {checking && <LoaderCircle size={13} className="animate-spin" />}
            {action.hint}
          </p>
          <Button
            busy={saving}
            disabled={action.disabled || saving}
            onClick={() => void action.run?.()}
          >
            {action.run === approve && <CheckCircle2 size={14} />}
            {action.label}
          </Button>
        </div>
      </div>
    </Modal>
  );
}
