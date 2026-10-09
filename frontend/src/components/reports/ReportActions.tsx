import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Download, Save } from "lucide-react";
import { reportApi } from "@/components/reports/Reportsapi";
import { Button } from "@/components/ui/button";
import { Modal } from "@/components/ui/dialog";
import {
  Badge,
  ErrorNotice,
  Field,
  Input,
  Select,
} from "@/components/ui/primitives";
import { ManagerInput } from "@/components/ui/filters";
import { RecordDetails } from "@/components/ui/data";
import { errorMessage } from "@/redux/axios";
import { lastWeek } from "@/utils/format";
import { showToast } from "@/utils/toast";
import type { FilterValues, Schema } from "@/types/contracts";

export function ReportActions({
  scope = {},
  onSaved,
}: {
  scope?: FilterValues;
  onSaved?: () => void;
}) {
  const navigate = useNavigate();
  const [mode, setMode] = useState<"save" | "export" | null>(null);
  const [form, setForm] = useState<FilterValues>({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<Schema<"ExportData">>();
  const [expiresAt, setExpiresAt] = useState(0);
  const [saved, setSaved] = useState<Schema<"SavedReportData">>();
  const open = (value: "save" | "export") => {
    setMode(value);
    setForm({
      ...lastWeek(),
      ...scope,
      format: "xlsx",
      needs_attention_only: "false",
      label: "",
    });
    setResult(undefined);
    setSaved(undefined);
    setError("");
  };
  const set = (field: string, value: string) =>
    setForm((previous) => ({ ...previous, [field]: value }));
  return (
    <>
      <div className="flex flex-wrap gap-2">
        <Button variant="secondary" onClick={() => open("export")}>
          <Download className="size-4" />
          Export
        </Button>
        <Button
          onClick={() => open("save")}
          disabled={Boolean(scope.report_id)}
          title={
            scope.report_id
              ? "Open a live report to save a new snapshot"
              : undefined
          }
        >
          <Save className="size-4" />
          Save snapshot
        </Button>
      </div>
      <Modal
        open={mode !== null}
        onOpenChange={(value) => {
          if (!value && !busy) setMode(null);
        }}
        title={
          mode === "save"
            ? "Save attendance snapshot"
            : "Export attendance report"
        }
        description={
          mode === "save"
            ? "Snapshots include all employees for these dates. Save once, then record HR reviews against the snapshot."
            : "Create an Excel workbook or CSV using a live date range or saved snapshot."
        }
      >
        <form
          className="space-y-5"
          onSubmit={async (event) => {
            event.preventDefault();
            setBusy(true);
            setError("");
            setResult(undefined);
            setSaved(undefined);
            try {
              if (
                !(mode === "export" && form.report_id) &&
                Boolean(form.date_from) !== Boolean(form.date_to)
              )
                throw new Error("Choose both start and end dates.");
              if (
                !(mode === "export" && form.report_id) &&
                form.date_from &&
                form.date_to &&
                form.date_from > form.date_to
              )
                throw new Error("Start date must be before end date.");
              if (mode === "save") {
                const response = await reportApi.save({
                  date_from: form.date_from ?? "",
                  date_to: form.date_to ?? "",
                  label: form.label?.trim() || null,
                });
                setSaved(response.data);
                onSaved?.();
                showToast(response.message);
              } else {
                const response = await reportApi.export({
                  date_from: form.date_from || null,
                  date_to: form.date_to || null,
                  report_id: form.report_id || null,
                  manager_name: form.manager_name?.trim() || null,
                  format: form.format as Schema<"ExportFormat">,
                  needs_attention_only: form.needs_attention_only === "true",
                });
                setResult(response.data);
                setExpiresAt(
                  Date.now() + response.data.expires_in_seconds * 1000,
                );
                showToast(response.message);
              }
            } catch (reason) {
              setError(errorMessage(reason));
            } finally {
              setBusy(false);
            }
          }}
        >
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="From date">
              <Input
                type="date"
                required={mode === "save"}
                value={form.date_from ?? ""}
                onChange={(event) => set("date_from", event.target.value)}
                disabled={mode === "export" && Boolean(form.report_id)}
              />
            </Field>
            <Field label="To date">
              <Input
                type="date"
                required={mode === "save"}
                value={form.date_to ?? ""}
                onChange={(event) => set("date_to", event.target.value)}
                disabled={mode === "export" && Boolean(form.report_id)}
              />
            </Field>
          </div>
          {mode === "save" ? (
            <Field
              label="Snapshot label"
              hint="Optional, up to 200 characters."
            >
              <Input
                value={form.label ?? ""}
                maxLength={200}
                onChange={(event) => set("label", event.target.value)}
              />
            </Field>
          ) : (
            <>
              <Field
                label="Saved report ID"
                hint="Optional. A saved report takes precedence over the date range."
              >
                <Input
                  value={form.report_id ?? ""}
                  onChange={(event) => set("report_id", event.target.value)}
                />
              </Field>
              <Field label="Manager" hint="Leave blank to export all teams.">
                <ManagerInput
                  value={form.manager_name ?? ""}
                  scope={form}
                  onChange={(value) => set("manager_name", value)}
                />
              </Field>
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label="File format">
                  <Select
                    value={form.format}
                    onChange={(event) => set("format", event.target.value)}
                  >
                    <option value="xlsx">Excel workbook (.xlsx)</option>
                    <option value="csv">CSV (.csv)</option>
                  </Select>
                </Field>
                <Field label="Employees to include">
                  <Select
                    value={form.needs_attention_only}
                    onChange={(event) =>
                      set("needs_attention_only", event.target.value)
                    }
                  >
                    <option value="false">All employees</option>
                    <option value="true">
                      Only employees with missed days
                    </option>
                  </Select>
                </Field>
              </div>
            </>
          )}
          {error && <ErrorNotice error={error} />}
          <Button type="submit" busy={busy} disabled={Boolean(saved)}>
            {mode === "save" ? "Save snapshot" : "Generate export"}
          </Button>
          {saved && (
            <div className="space-y-4">
              <Badge tone="good">Snapshot saved</Badge>
              <RecordDetails value={saved} />
              <Button
                variant="secondary"
                onClick={() => {
                  setMode(null);
                  navigate(
                    `/reports?tab=employees&employees.report_id=${encodeURIComponent(saved.report_id)}`,
                  );
                }}
              >
                Open snapshot & review employees
              </Button>
            </div>
          )}
          {result && (
            <div className="space-y-3 rounded-lg border border-border bg-muted/40 p-4">
              <a
                className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-primary px-4 text-sm font-medium text-white dark:text-slate-950"
                href={result.file_url}
                target="_blank"
                rel="noopener noreferrer"
              >
                <Download className="size-4" />
                Download {result.file_name}
              </a>
              <p className="text-xs text-muted-foreground">
                Link expires {new Date(expiresAt).toLocaleString()}.
              </p>
            </div>
          )}
        </form>
      </Modal>
    </>
  );
}
