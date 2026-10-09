import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { rosterApi } from "@/components/roster/Rosterapi";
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

export default function Roster() {
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const tab = params.get("tab") ?? "employees";
  const [fileId, setFileId] = useState("");
  const [effective, setEffective] = useState("");
  const [preview, setPreview] = useState<Schema<"RosterPreviewData">>();
  const [saved, setSaved] = useState<Schema<"RosterVersionData">>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [revision, setRevision] = useState(0);
  const clearPreview = () => {
    setPreview(undefined);
    setSaved(undefined);
    setError("");
  };
  return (
    <>
      <PageTitle
        title="Employee roster"
        description="Manage effective-dated office schedules, compare changes, and find employees or managers."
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
            value: "employees",
            label: "Employees",
            content: (
              <ResourceList
                path="/api/roster/employees"
                namespace="employees"
                title="Roster employees"
                loader={rosterApi.employees}
                revision={revision}
                select={(response) => ({
                  rows: response.data.employees,
                  total: response.total,
                  limit: response.limit,
                  offset: response.offset,
                  meta: (
                    <p className="mb-4 text-sm text-muted-foreground">
                      Effective from {response.data.effective_from} · Version{" "}
                      {response.data.roster_version_id}
                    </p>
                  ),
                })}
                columns={[
                  { key: "employee_code", title: "Code" },
                  { key: "employee_name", title: "Employee" },
                  { key: "manager_name", title: "Manager" },
                  { key: "office_location" },
                  { key: "office_days" },
                ]}
                rowKey={(row) => row.employee_code}
              />
            ),
          },
          {
            value: "upload",
            label: "New roster",
            content: (
              <>
                <Card title="1. Upload the roster">
                  <UploadWidget
                    spreadsheet
                    disabled={busy}
                    onUploaded={(file) => {
                      setFileId(file.file_upload_id);
                      clearPreview();
                    }}
                  />
                </Card>
                <Card title="2. Preview changes">
                  <form
                    className="space-y-4"
                    onSubmit={async (event) => {
                      event.preventDefault();
                      setBusy(true);
                      clearPreview();
                      try {
                        const response = await rosterApi.preview({
                          file_upload_id: fileId.trim(),
                          effective_from: effective,
                        });
                        setPreview(response.data);
                      } catch (reason) {
                        setError(errorMessage(reason));
                      } finally {
                        setBusy(false);
                      }
                    }}
                  >
                    <div className="grid gap-4 sm:grid-cols-2">
                      <Field
                        label="Uploaded file ID"
                        hint="Filled after upload. You can also use an existing completed upload."
                      >
                        <Input
                          required
                          disabled={busy}
                          value={fileId}
                          onChange={(event) => {
                            setFileId(event.target.value);
                            clearPreview();
                          }}
                        />
                      </Field>
                      <Field label="Effective from">
                        <Input
                          type="date"
                          required
                          disabled={busy}
                          value={effective}
                          onChange={(event) => {
                            setEffective(event.target.value);
                            clearPreview();
                          }}
                        />
                      </Field>
                    </div>
                    {error && <ErrorNotice error={error} />}
                    <Button
                      type="submit"
                      busy={busy}
                      disabled={!fileId || !effective}
                    >
                      Preview roster
                    </Button>
                  </form>
                </Card>
                {preview && (
                  <Card
                    title="3. Check & approve"
                    action={
                      <Badge tone={preview.can_save ? "good" : "warning"}>
                        {preview.duplicate
                          ? "Already saved"
                          : preview.can_save
                            ? "Ready to save"
                            : "Fix file errors"}
                      </Badge>
                    }
                  >
                    <div className="mb-5 grid gap-4 sm:grid-cols-4">
                      {[
                        ["Employees", preview.employee_count],
                        ["Managers", preview.manager_count],
                        ["Not scheduled", preview.not_scheduled_count],
                        ["Blocking errors", preview.error_count],
                      ].map(([name, value]) => (
                        <div key={name} className="rounded-lg bg-muted/60 p-4">
                          <p className="text-xs text-muted-foreground">
                            {name}
                          </p>
                          <p className="mt-1 text-2xl font-semibold">{value}</p>
                        </div>
                      ))}
                    </div>
                    <details className="mb-5">
                      <summary className="min-h-11 cursor-pointer text-sm font-medium">
                        Full preview, errors, warnings & changes
                      </summary>
                      <RecordDetails value={preview} />
                    </details>
                    <DataTable
                      rows={preview.employees.slice(0, 10)}
                      columns={[
                        { key: "employee_code" },
                        { key: "employee_name" },
                        { key: "manager_name" },
                        { key: "office_days" },
                      ]}
                    />
                    <p className="my-3 text-xs text-muted-foreground">
                      First 10 employees shown above. Open the full preview to
                      inspect every employee and change.
                    </p>
                    <Button
                      busy={busy}
                      disabled={!preview.can_save || Boolean(saved)}
                      onClick={async () => {
                        setBusy(true);
                        setError("");
                        try {
                          const response = await rosterApi.save({
                            file_upload_id: fileId.trim(),
                            effective_from: effective,
                          });
                          setSaved(response.data);
                          setRevision((value) => value + 1);
                          showToast(response.message);
                        } catch (reason) {
                          setError(errorMessage(reason));
                        } finally {
                          setBusy(false);
                        }
                      }}
                    >
                      {preview.duplicate
                        ? "Confirm existing version"
                        : "Approve & save roster"}
                    </Button>
                    {error && (
                      <div className="mt-4">
                        <ErrorNotice error={error} />
                      </div>
                    )}
                    {saved && (
                      <div className="mt-5">
                        <Badge tone="good">Roster confirmed</Badge>
                        <RecordDetails value={saved} />
                      </div>
                    )}
                  </Card>
                )}
              </>
            ),
          },
          {
            value: "versions",
            label: "Versions",
            content: (
              <ResourceList
                path="/api/roster/versions"
                namespace="versions"
                title="Roster versions"
                loader={rosterApi.versions}
                revision={revision}
                select={(response) => ({ ...response, rows: response.data })}
                columns={[
                  { key: "file_name" },
                  { key: "effective_from" },
                  { key: "employee_count", title: "Employees" },
                  { key: "manager_count", title: "Managers" },
                  {
                    key: "in_use_today",
                    render: (row) =>
                      row.in_use_today ? (
                        <Badge tone="good">In use today</Badge>
                      ) : (
                        <Badge>Historical / future</Badge>
                      ),
                  },
                  { key: "created_at" },
                ]}
                rowKey={(row) => row.roster_version_id}
                actions={(row) => (
                  <Button
                    variant="secondary"
                    onClick={() =>
                      navigate(
                        `/roster?employees.roster_version_id=${encodeURIComponent(row.roster_version_id)}`,
                      )
                    }
                  >
                    View employees
                  </Button>
                )}
              />
            ),
          },
          {
            value: "managers",
            label: "Manager directory",
            content: (
              <ResourceList
                path="/api/roster/managers"
                namespace="managers"
                title="Manager directory"
                loader={rosterApi.managers}
                revision={revision}
                select={(response) => ({ ...response, rows: response.data })}
                columns={[
                  { key: "manager_name", title: "Manager" },
                  { key: "employee_count", title: "Employees" },
                ]}
                rowKey={(row) => row.manager_name}
              />
            ),
          },
        ]}
      />
    </>
  );
}
