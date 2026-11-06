import { useId, useRef, useState } from "react";
import { Download, LoaderCircle, UploadCloud } from "lucide-react";
import { errorMessage } from "@/redux/axios";
import { cn } from "@/utils/cn";

const ACCEPTED = [".xlsx", ".csv"];

const sizeLabel = (bytes: number) =>
  bytes < 1024 * 1024
    ? `${Math.max(1, Math.round(bytes / 1024))} KB`
    : `${(bytes / 1024 / 1024).toFixed(1)} MB`;

export function FileDrop({
  onDownloadTemplate,
  file,
  disabled = false,
  onFile,
}: {
  onDownloadTemplate?: () => Promise<unknown>;
  file?: File;
  disabled?: boolean;
  onFile: (file: File) => void;
}) {
  const id = useId();
  const input = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState("");
  const [downloading, setDownloading] = useState(false);

  const take = (picked?: File) => {
    if (!picked) return;
    if (
      !ACCEPTED.some((extension) =>
        picked.name.toLowerCase().endsWith(extension),
      )
    ) {
      setError("Choose an Excel .xlsx or a .csv file.");
      return;
    }
    setError("");
    onFile(picked);
  };

  return (
    <div
      className={cn("file-drop", dragging && "dragging", file && "has-file")}
      onDragOver={(event) => {
        if (disabled) return;
        event.preventDefault();
        event.dataTransfer.dropEffect = "copy";
        setDragging(true);
      }}
      onDragLeave={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget as Node | null))
          setDragging(false);
      }}
      onDrop={(event) => {
        event.preventDefault();
        setDragging(false);
        if (!disabled) take(event.dataTransfer.files?.[0]);
      }}
    >
      <button
        type="button"
        className="file-drop-target"
        disabled={disabled}
        aria-describedby={error ? `${id}-error` : undefined}
        onClick={() => input.current?.click()}
      >
        <UploadCloud size={14} className="shrink-0" />
        {file ? (
          <>
            <strong>{file.name}</strong>
            <span>{sizeLabel(file.size)}, click to replace</span>
          </>
        ) : (
          <>
            <strong>
              {dragging ? "Drop the file here" : "Choose or drop a file"}
            </strong>
            <span>.xlsx or .csv</span>
          </>
        )}
      </button>
      {onDownloadTemplate && (
        <button
          type="button"
          className="inline-link"
          disabled={downloading}
          title="Template with example rows and a guide for every column"
          onClick={async () => {
            setDownloading(true);
            setError("");
            try {
              await onDownloadTemplate();
            } catch (reason) {
              setError(errorMessage(reason));
            } finally {
              setDownloading(false);
            }
          }}
        >
          {downloading ? (
            <LoaderCircle size={14} className="animate-spin" />
          ) : (
            <Download size={14} />
          )}
          Template
        </button>
      )}
      <input
        ref={input}
        type="file"
        hidden
        accept={ACCEPTED.join(",")}
        disabled={disabled}
        onChange={(event) => {
          take(event.target.files?.[0]);
          event.target.value = "";
        }}
      />
      {error && (
        <p id={`${id}-error`} role="alert" className="file-drop-error">
          {error}
        </p>
      )}
    </div>
  );
}
