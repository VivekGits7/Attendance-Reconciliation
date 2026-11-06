import { useRef, useState } from "react";
import { BookmarkPlus, Download, UploadCloud } from "lucide-react";
import { reportApi } from "@/components/reports/Reportsapi";
import { Button } from "@/components/ui/button";
import { Modal } from "@/components/ui/dialog";
import { DataTable } from "@/components/ui/data";
import { ErrorNotice } from "@/components/ui/primitives";
import { errorMessage } from "@/redux/axios";
import { showToast } from "@/utils/toast";
import type { Schema } from "@/types/contracts";

const count = (value: number, word: string) =>
  `${value} ${word}${value === 1 ? "" : "s"}`;

export function ManagerPacksDialog({
  reportId,
  close,
  onSaveFirst,
  onChanged,
}: {
  reportId: string;
  close: () => void;
  onSaveFirst: () => void;
  onChanged: () => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [downloading, setDownloading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<Schema<"ActionImportData">>();
  const busy = downloading || uploading;
  return (
    <Modal
      open
      onOpenChange={(open) => {
        if (!open && !busy) close();
      }}
      title="Manager packs"
      description="One Excel per manager, with their exceptions plus Action and Remarks columns."
    >
      {!reportId ? (
        <div className="space-y-3">
          <p className="text-xs leading-5 text-muted-foreground">
            Packs come from a saved report, so every manager sees the same
            numbers and their actions have one place to land. Save this period
            first.
          </p>
          <div className="dialog-actions">
            <Button onClick={onSaveFirst}>
              <BookmarkPlus size={14} /> Save this period
            </Button>
          </div>
        </div>
      ) : (
        <div className="grid gap-3">
          <div>
            <section className="pack-step">
              <div>
                <h3>Send the packs</h3>
                <p>
                  Download a zip with one file per manager who has exceptions,
                  then share each file with its manager.
                </p>
              </div>
              <Button
                variant="secondary"
                busy={downloading}
                disabled={busy}
                onClick={async () => {
                  setDownloading(true);
                  setError("");
                  try {
                    const name = await reportApi.managerPacks(reportId);
                    showToast(`${name} downloaded`);
                    onChanged();
                  } catch (reason) {
                    setError(errorMessage(reason));
                  } finally {
                    setDownloading(false);
                  }
                }}
              >
                <Download size={14} /> Download all packs
              </Button>
            </section>
            <section className="pack-step">
              <div>
                <h3>Record what came back</h3>
                <p>
                  Upload the filled packs, one or many. A person stays an open
                  item until Action has text, and a blank cell never clears an
                  action already saved.
                </p>
              </div>
              <input
                ref={input}
                type="file"
                accept=".xlsx,.csv"
                multiple
                aria-label="Filled manager packs"
                className="sr-only"
                onChange={async (event) => {
                  const files = [...(event.target.files ?? [])];
                  event.target.value = "";
                  if (!files.length) return;
                  setUploading(true);
                  setError("");
                  setResult(undefined);
                  try {
                    const response = await reportApi.importActions(
                      reportId,
                      files,
                    );
                    setResult(response.data);
                    showToast(response.message);
                    onChanged();
                  } catch (reason) {
                    setError(errorMessage(reason));
                  } finally {
                    setUploading(false);
                  }
                }}
              />
              <Button
                variant="secondary"
                busy={uploading}
                disabled={busy}
                onClick={() => input.current?.click()}
              >
                <UploadCloud size={14} /> Upload filled packs
              </Button>
            </section>
          </div>
          {error && <ErrorNotice error={error} />}
          {result && (
            <section className="space-y-2" aria-live="polite">
              <p className="text-xs">
                {count(result.updated, "action")} saved ·{" "}
                {count(result.blank_rows, "row")} left blank ·{" "}
                {count(result.error_count, "row")} not used
              </p>
              {result.errors.length > 0 && (
                <DataTable
                  rows={result.errors}
                  columns={[
                    { key: "row", title: "Row" },
                    { key: "message", title: "What to check" },
                  ]}
                />
              )}
            </section>
          )}
        </div>
      )}
    </Modal>
  );
}
