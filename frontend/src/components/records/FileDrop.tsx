import { useId, useRef, useState, type ReactNode } from "react";
import {
  Download,
  FileSpreadsheet,
  LoaderCircle,
  UploadCloud,
} from "lucide-react";
import { errorMessage } from "@/redux/axios";
import { cn } from "@/utils/cn";

const ACCEPTED = [".xlsx", ".csv"];

const sizeLabel = (bytes: number) =>
  bytes < 1024 * 1024
    ? `${Math.max(1, Math.round(bytes / 1024))} KB`
    : `${(bytes / 1024 / 1024).toFixed(1)} MB`;

export function FileDrop({
  title,
  description,
  onDownloadTemplate,
  icon,
  children,
  file,
  disabled = false,
  compact = false,
  onFile,
}: {
  title: string;
  description?: string;
  onDownloadTemplate?: () => Promise<unknown>;
  icon?: ReactNode;
  children?: ReactNode;
  file?: File;
  disabled?: boolean;
  compact?: boolean;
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
      className={cn(
        "file-drop",
        compact && "compact",
        dragging && "dragging",
        file && "has-file",
        disabled && "disabled",
      )}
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
      <div className="file-drop-heading">
        <span className="file-drop-icon">
          {icon ?? <FileSpreadsheet size={18} />}
        </span>
        <div className="min-w-0 flex-1">
          <h3>{title}</h3>
          {description && <p>{description}</p>}
        </div>
        {onDownloadTemplate && (
          <button
            type="button"
            className="inline-link file-drop-template-link"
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
            {downloading ? "Preparing…" : "Template"}
            {downloading ? (
              <LoaderCircle size={14} className="animate-spin" />
            ) : (
              <Download size={14} />
            )}
          </button>
        )}
      </div>
      {children}
      <button
        type="button"
        className="file-drop-target"
        disabled={disabled}
        aria-describedby={error ? `${id}-error` : undefined}
        onClick={() => input.current?.click()}
      >
        <UploadCloud size={20} />
        {file ? (
          <>
            <strong>{file.name}</strong>
            <span>{sizeLabel(file.size)} · click to replace</span>
          </>
        ) : (
          <>
            <strong>
              {dragging
                ? "Drop the file here"
                : "Drop a file or click to upload"}
            </strong>
            <span>.xlsx or .csv</span>
          </>
        )}
      </button>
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
