import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { punchApi } from "@/components/punches/Punchesapi";
import { UploadWidget } from "@/components/uploads/UploadWidget";
import { TabView } from "@/components/ui/tabs";
import { Button } from "@/components/ui/button";
import {
  Badge,
  Card,
  ErrorNotice,
  Field,
  Input,
  PageTitle,
} from "@/components/ui/primitives";
import { RecordDetails, DataTable } from "@/components/ui/data";
import { ResourceList } from "@/components/ui/resourceList";
import { errorMessage } from "@/redux/axios";
import { showToast } from "@/utils/toast";
import type { Schema } from "@/types/contracts";

export default function Punches() {
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const tab = params.get("tab") ?? "records";
  const [fileId, setFileId] = useState("");
  const [preview, setPreview] = useState<Schema<"PunchPreviewData">>();
  const [imported, setImported] = useState<Schema<"PunchImportData">>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [revision, setRevision] = useState(0);
  const clear = () => {
    setPreview(undefined);
    setImported(undefined);
    setError("");
  };
  return (
    <>
      <PageTitle
        title="Access-card records"
        description="Import attendance files, inspect raw punches, and resolve unmatched employee codes."
      />
      <TabView
        value={tab}
        onChange={(value) =>
          setParams((previous) => {
            previous.set("tab", value);
            return previous;
          })
        }
        tabs={[
          {
            value: "records",
            label: "Punch records",
            content: (
              <ResourceList
                path="/api/punches"
                namespace="records"
                title="Recorded punches"
                loader={punchApi.records}
                revision={revision}
                select={(response) => ({ ...response, rows: response.data })}
                columns={[
                  { key: "employee_code" },
                  { key: "attendance_date" },
                  { key: "first_punch" },
                  { key: "last_punch" },
                ]}
                rowKey={(row) => row.punch_id}
              />
            ),
          },
          {
            value: "import",
            label: "Import file",
            content: (
              <>
                <Card title="1. Upload access-card data">
                  <UploadWidget
                    spreadsheet
                    disabled={busy}
                    onUploaded={(file) => {
                      setFileId(file.file_upload_id);
                      clear();
                    }}
                  />
                </Card>
                <Card title="2. Preview the import">
                  <form
                    className="space-y-4"
                    onSubmit={async (event) => {
                      event.preventDefault();
                      setBusy(true);
                      clear();
                      try {
                        const response = await punchApi.preview({
                          file_upload_id: fileId.trim(),
                        });
                        setPreview(response.data);
                      } catch (reason) {
                        setError(errorMessage(reason));
                      } finally {
                        setBusy(false);
                      }
                    }}
                  >
                    <Field
                      label="Uploaded file ID"
                      hint="Filled after upload, or use an existing completed upload."
                    >
                      <Input
                        required
                        disabled={busy}
                        value={fileId}
                        onChange={(event) => {
                          setFileId(event.target.value);
                          clear();
                        }}
                      />
                    </Field>
                    {error && <ErrorNotice error={error} />}
                    <Button type="submit" busy={busy} disabled={!fileId}>
                      Preview import
                    </Button>
                  </form>
                </Card>
                {preview && (
                  <Card
                    title="3. Check & approve"
                    action={
                      <Badge tone={preview.can_import ? "good" : "warning"}>
                        {preview.duplicate_file
                          ? "Duplicate file"
                          : preview.can_import
                            ? "Ready to import"
                            : "Needs corrections"}
                      </Badge>
                    }
                  >
                    <div className="grid gap-4 sm:grid-cols-4">
                      {[
                        ["Source rows", preview.source_rows],
                        ["To add", preview.to_add],
                        ["To skip", preview.to_skip],
                        ["Conflicts", preview.conflicts.length],
                      ].map(([name, count]) => (
                        <div className="rounded-lg bg-muted/60 p-4" key={name}>
                          <p className="text-xs text-muted-foreground">
                            {name}
                          </p>
                          <p className="mt-1 text-2xl font-semibold">{count}</p>
                        </div>
                      ))}
                    </div>
                    <p className="my-4 text-sm text-muted-foreground">
                      {preview.date_from ?? "No dates"} –{" "}
                      {preview.date_to ?? "No dates"} · {preview.merged_rows}{" "}
                      merged rows · {preview.weekend_rows} weekend rows ·{" "}
                      {preview.single_punch_days} single-punch days
                    </p>
                    {preview.errors.length > 0 && (
                      <ErrorNotice
                        error={`${preview.error_count} blocking errors. Inspect the full preview below and correct the source file.`}
                      />
                    )}
                    {preview.conflicts.length > 0 && (
                      <div className="my-5">
                        <h3 className="mb-3 font-medium">
                          Conflicting punches
                        </h3>
                        <DataTable
                          rows={preview.conflicts}
                          columns={[
                            { key: "employee_code" },
                            { key: "attendance_date" },
                            { key: "saved_first" },
                            { key: "saved_last" },
                            { key: "incoming_first" },
                            { key: "incoming_last" },
                          ]}
                        />
                      </div>
                    )}
                    {preview.unmatched.length > 0 && (
                      <div className="my-5">
                        <h3 className="mb-3 font-medium">
                          Unmatched employees
                        </h3>
                        <DataTable
                          rows={preview.unmatched}
                          columns={[
                            { key: "employee_code" },
                            { key: "card_name" },
                            { key: "days" },
                          ]}
                        />
                      </div>
                    )}
                    <details className="my-5">
                      <summary className="min-h-11 cursor-pointer text-sm font-medium">
                        Full preview & file errors
                      </summary>
                      <RecordDetails value={preview} />
                    </details>
                    <Button
                      busy={busy}
                      disabled={!preview.can_import || Boolean(imported)}
                      onClick={async () => {
                        setBusy(true);
                        setError("");
                        try {
                          const response = await punchApi.import({
                            file_upload_id: fileId.trim(),
                          });
                          setImported(response.data);
                          setRevision((value) => value + 1);
                          showToast(response.message);
                        } catch (reason) {
                          setError(errorMessage(reason));
                        } finally {
                          setBusy(false);
                        }
                      }}
                    >
                      {preview.duplicate_file
                        ? "Confirm existing import"
                        : "Approve & import punches"}
                    </Button>
                    {error && (
                      <div className="mt-4">
                        <ErrorNotice error={error} />
                      </div>
                    )}
                    {imported && (
                      <div className="mt-5">
                        <Badge tone="good">Import confirmed</Badge>
                        <RecordDetails value={imported} />
                      </div>
                    )}
                  </Card>
                )}
              </>
            ),
          },
          {
            value: "imports",
            label: "Import history",
            content: (
              <ResourceList
                path="/api/punches/imports"
                namespace="imports"
                title="Imported files"
                loader={punchApi.imports}
                revision={revision}
                select={(response) => ({ ...response, rows: response.data })}
                columns={[
                  { key: "file_name" },
                  { key: "source_rows" },
                  { key: "added" },
                  { key: "skipped" },
                  { key: "date_from" },
                  { key: "date_to" },
                  { key: "created_at" },
                ]}
                rowKey={(row) => row.punch_import_id}
                actions={(row) => (
                  <Button
                    variant="secondary"
                    onClick={() =>
                      navigate(
                        `/punches?records.punch_import_id=${encodeURIComponent(row.punch_import_id)}`,
                      )
                    }
                  >
                    View punches
                  </Button>
                )}
              />
            ),
          },
          {
            value: "unmatched",
            label: "Unmatched codes",
            content: (
              <ResourceList
                path="/api/punches/unmatched"
                namespace="unmatched"
                title="Codes without a matching roster employee"
                loader={punchApi.unmatched}
                revision={revision}
                select={(response) => ({ ...response, rows: response.data })}
                columns={[
                  { key: "employee_code" },
                  { key: "days" },
                  { key: "first_date" },
                  { key: "last_date" },
                ]}
                rowKey={(row) => row.employee_code}
              />
            ),
          },
        ]}
      />
    </>
  );
}
