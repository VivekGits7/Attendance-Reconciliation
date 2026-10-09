import { useRef, useState } from "react";
import { FileUp } from "lucide-react";
import { uploadApi } from "@/components/uploads/Uploadsapi";
import { Button } from "@/components/ui/button";
import { ErrorNotice, Field, Input, Select } from "@/components/ui/primitives";
import { useAppDispatch } from "@/redux/hooks";
import { uploadRecorded } from "@/redux/commonSlice";
import { errorMessage } from "@/redux/axios";
import { showToast } from "@/utils/toast";
import type { Schema } from "@/types/contracts";

export function UploadWidget({
  onUploaded,
  spreadsheet = false,
  defaultFolder = "documents",
  disabled = false,
}: {
  onUploaded?: (
    file: Schema<"FileUploadData">,
    signed: Schema<"PresignedUploadData">,
  ) => void;
  spreadsheet?: boolean;
  defaultFolder?: Schema<"UploadFolder">;
  disabled?: boolean;
}) {
  const dispatch = useAppDispatch();
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [folder, setFolder] = useState<Schema<"UploadFolder">>(defaultFolder);
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState("");
  return (
    <form
      className="space-y-4"
      onSubmit={async (event) => {
        event.preventDefault();
        if (!file) return;
        setBusy(true);
        setError("");
        setProgress(0);
        try {
          const result = await uploadApi.upload(file, folder, setProgress);
          dispatch(uploadRecorded(result.file));
          onUploaded?.(result.file, result.signed);
          showToast(`${result.file.file_name} uploaded`);
          setFile(null);
          if (input.current) input.current.value = "";
        } catch (reason) {
          setError(errorMessage(reason));
        } finally {
          setBusy(false);
        }
      }}
    >
      <div className="grid gap-4 sm:grid-cols-[1fr_180px]">
        <Field
          label={spreadsheet ? "Spreadsheet" : "Choose a file"}
          hint={
            spreadsheet
              ? "Excel .xlsx or CSV. Upload completes before previewing."
              : "Files are uploaded securely and confirmed by the service."
          }
        >
          <Input
            ref={input}
            type="file"
            accept={spreadsheet ? ".xlsx,.csv" : undefined}
            disabled={busy || disabled}
            onChange={(event) => {
              setFile(event.target.files?.[0] ?? null);
              setError("");
            }}
          />
        </Field>
        <Field label="File category">
          <Select
            value={folder}
            disabled={busy || disabled}
            onChange={(event) =>
              setFolder(event.target.value as Schema<"UploadFolder">)
            }
          >
            {["uploads", "avatars", "documents", "audio"].map((value) => (
              <option key={value}>{value}</option>
            ))}
          </Select>
        </Field>
      </div>
      {error && <ErrorNotice error={error} />}
      {busy && (
        <div role="status" className="space-y-2">
          <p className="text-sm text-muted-foreground">
            {progress >= 100
              ? "Confirming uploaded file…"
              : `Uploading… ${progress}%`}
          </p>
          <progress
            className="h-2 w-full accent-primary"
            value={progress}
            max={100}
            aria-label="Upload progress"
          />
        </div>
      )}
      <Button type="submit" busy={busy} disabled={!file || disabled}>
        <FileUp className="size-4" />
        Upload file
      </Button>
    </form>
  );
}
