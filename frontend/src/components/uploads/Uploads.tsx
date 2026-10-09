import { useState } from "react";
import { Download } from "lucide-react";
import { uploadApi } from "@/components/uploads/Uploadsapi";
import { UploadWidget } from "@/components/uploads/UploadWidget";
import { Button } from "@/components/ui/button";
import { Modal } from "@/components/ui/dialog";
import {
  Card,
  ErrorNotice,
  Field,
  Input,
  PageTitle,
} from "@/components/ui/primitives";
import { DataTable, RecordDetails } from "@/components/ui/data";
import { useAppDispatch, useAppSelector } from "@/redux/hooks";
import { uploadRecorded, uploadRemoved } from "@/redux/commonSlice";
import { errorMessage } from "@/redux/axios";
import { showToast } from "@/utils/toast";
import type { Schema } from "@/types/contracts";

export default function Uploads() {
  const files = useAppSelector((state) => state.common.uploads);
  const dispatch = useAppDispatch();
  const [id, setId] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [download, setDownload] = useState<Schema<"DownloadUrlData">>();
  const [expiry, setExpiry] = useState("");
  const [removeId, setRemoveId] = useState("");
  const [lastUpload, setLastUpload] = useState<Schema<"PresignedUploadData">>();
  const loadDownload = async (fileId: string) => {
    setBusy(true);
    setError("");
    setDownload(undefined);
    try {
      const result = await uploadApi.download(fileId.trim());
      setDownload(result.data);
      setExpiry(
        new Date(Date.now() + result.data.expires_in * 1000).toLocaleString(),
      );
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setBusy(false);
    }
  };
  return (
    <>
      <PageTitle
        title="Files"
        description="Upload files, confirm completed uploads, and create download links. Files uploaded during this session appear below."
      />
      <Card title="Upload a file">
        <UploadWidget onUploaded={(_file, signed) => setLastUpload(signed)} />
        {lastUpload && (
          <p className="mt-4 break-all text-xs leading-5 text-muted-foreground">
            Upload ID: {lastUpload.file_upload_id} · Storage key:{" "}
            {lastUpload.object_key} · Maximum size:{" "}
            {(lastUpload.max_file_size / 1024 / 1024).toFixed(0)} MB · Upload
            link lifetime: {lastUpload.expires_in} seconds
          </p>
        )}
      </Card>
      <Card title="Files from this session">
        <DataTable
          rows={files}
          columns={[
            { key: "file_name" },
            { key: "content_type", title: "File type" },
            {
              key: "file_size",
              title: "Size",
              render: (row) =>
                row.file_size == null
                  ? "—"
                  : `${(row.file_size / 1024).toFixed(1)} KB`,
            },
            { key: "folder", title: "Category" },
            { key: "status" },
            { key: "created_at" },
          ]}
          rowKey={(row) => row.file_upload_id}
          emptyMessage="Upload a file above, or use a known upload ID below to manage an existing file."
          actions={(row) => (
            <>
              <Button
                variant="secondary"
                disabled={busy}
                onClick={() => void loadDownload(row.file_upload_id)}
              >
                Download
              </Button>
              <Button
                variant="ghost"
                disabled={busy}
                onClick={() => {
                  setError("");
                  setRemoveId(row.file_upload_id);
                }}
              >
                Delete
              </Button>
            </>
          )}
        />
      </Card>
      <Card title="Manage an existing file">
        <form
          className="space-y-4"
          onSubmit={(event) => {
            event.preventDefault();
            void loadDownload(id);
          }}
        >
          <Field
            label="Upload ID"
            hint="Use the ID from an earlier upload to download, confirm, or delete that file."
          >
            <Input
              required
              value={id}
              onChange={(event) => {
                setId(event.target.value);
                setError("");
                setDownload(undefined);
              }}
            />
          </Field>
          <div className="flex flex-wrap gap-2">
            <Button type="submit" busy={busy} disabled={!id}>
              Create download link
            </Button>
            <Button
              variant="secondary"
              busy={busy}
              disabled={!id}
              onClick={async () => {
                setBusy(true);
                setError("");
                try {
                  const result = await uploadApi.complete(id.trim());
                  dispatch(uploadRecorded(result.data));
                  showToast(result.message);
                } catch (reason) {
                  setError(errorMessage(reason));
                } finally {
                  setBusy(false);
                }
              }}
            >
              Confirm uploaded file
            </Button>
            <Button
              variant="secondary"
              disabled={busy || !id}
              onClick={() => {
                setError("");
                setRemoveId(id.trim());
              }}
            >
              Delete file
            </Button>
          </div>
        </form>
        {error && !removeId && (
          <div className="mt-4">
            <ErrorNotice error={error} />
          </div>
        )}
        {download && (
          <div className="mt-5 space-y-3 rounded-lg border border-border bg-muted/40 p-4">
            <a
              href={download.download_url}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-primary px-4 text-sm font-medium text-white dark:text-slate-950"
            >
              <Download className="size-4" />
              Download {download.file_name}
            </a>
            <p className="text-xs text-muted-foreground">
              {download.content_type} · Link expires {expiry}
            </p>
            <details>
              <summary className="min-h-11 cursor-pointer text-sm">
                Download details
              </summary>
              <RecordDetails value={download} />
            </details>
          </div>
        )}
      </Card>
      <Modal
        open={Boolean(removeId)}
        onOpenChange={(open) => {
          if (!open && !busy) setRemoveId("");
        }}
        title="Delete this file?"
        description="This permanently removes the uploaded file. Stored roster and punch records are kept."
      >
        <div className="space-y-5">
          <p className="break-all text-sm text-muted-foreground">
            Upload ID: {removeId}
          </p>
          {error && <ErrorNotice error={error} />}
          <Button
            variant="danger"
            busy={busy}
            onClick={async () => {
              setBusy(true);
              setError("");
              try {
                const response = await uploadApi.remove(removeId);
                dispatch(uploadRemoved(removeId));
                setRemoveId("");
                setDownload(undefined);
                showToast(response.message);
              } catch (reason) {
                setError(errorMessage(reason));
              } finally {
                setBusy(false);
              }
            }}
          >
            Delete file
          </Button>
        </div>
      </Modal>
    </>
  );
}
