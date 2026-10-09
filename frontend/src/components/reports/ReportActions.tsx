import { useState } from "react";
import { Download, Save, Check } from "lucide-react";
import { reportApi } from "@/components/reports/Reportsapi";
import { Button } from "@/components/ui/button";
import { Modal } from "@/components/ui/dialog";
import { ErrorNotice, Field, Input } from "@/components/ui/primitives";
import { Dropdown } from "@/components/ui/Dropdown";
import { errorMessage } from "@/redux/axios";
import { showToast } from "@/utils/toast";
import type { FilterValues, Schema } from "@/types/contracts";

export function ReportActions({
  scope,
  onSaved,
  onExported,
  disabled = false,
}: {
  scope: FilterValues;
  onSaved: (report: Schema<"SavedReportData">) => void;
  onExported: () => void;
  disabled?: boolean;
}) {
  const [mode, setMode] = useState<"save" | "export" | null>(null);
  const [name, setName] = useState("");
  const [format, setFormat] = useState<Schema<"ExportFormat">>("xlsx");
  const [attention, setAttention] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const open = (next: typeof mode) => {
    setError("");
    setName("");
    setMode(next);
  };
  return (
    <>
      <div className="flex flex-wrap gap-2">
        <Button
          variant="secondary"
          disabled={disabled || Boolean(scope.report_id)}
          onClick={() => open("save")}
          title={scope.report_id ? "This report is already saved" : undefined}
        >
          <Save size={15} /> Save for review
        </Button>
        <Button
          variant="secondary"
          disabled={disabled}
          onClick={() => open("export")}
        >
          <Download size={15} /> Export report
        </Button>
      </div>
      <Modal
        open={mode !== null}
        onOpenChange={(value) => {
          if (!value && !busy) setMode(null);
        }}
        title={
          mode === "save"
            ? "Save this report for review"
            : "Export attendance report"
        }
        description={`${scope.date_from} — ${scope.date_to}${scope.manager_name ? ` · ${scope.manager_name}` : " · All teams"}`}
      >
        <form
          className="mx-auto max-w-xl space-y-5"
          onSubmit={async (event) => {
            event.preventDefault();
            setBusy(true);
            setError("");
            try {
              if (mode === "save") {
                const response = await reportApi.save({
                  date_from: scope.date_from,
                  date_to: scope.date_to,
                  label: name.trim() || null,
                });
                onSaved(response.data);
                showToast("Report saved. You can now record HR reviews.");
              } else {
                await reportApi.export({
                  date_from: scope.date_from,
                  date_to: scope.date_to,
                  report_id: scope.report_id || null,
                  manager_name: scope.manager_name || null,
                  format,
                  needs_attention_only: attention,
                });
                onExported();
                showToast("Your report is ready to download.");
              }
              setMode(null);
            } catch (reason) {
              setError(errorMessage(reason));
            } finally {
              setBusy(false);
            }
          }}
        >
          {mode === "save" ? (
            <>
              <Field
                label="Report name"
                hint="Optional. Give this period a name you’ll recognise."
              >
                <Input
                  placeholder="e.g. October · Week 1"
                  maxLength={200}
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                />
              </Field>
              <p className="text-sm leading-6 text-muted-foreground">
                A snapshot keeps attendance for all teams at the time you save.
                HR reviews and notes stay attached to this report.
              </p>
            </>
          ) : (
            <>
              <Field label="File format">
                <Dropdown
                  ariaLabel="File format"
                  value={format}
                  onChange={(value) => setFormat(value as typeof format)}
                  options={[
                    {
                      value: "xlsx",
                      label:
                        "Excel workbook · Summary, employees, missed dates & managers",
                    },
                    { value: "csv", label: "CSV · Employee attendance" },
                  ]}
                />
              </Field>
              <label className="flex min-h-11 items-center gap-3 text-sm">
                <input
                  type="checkbox"
                  className="size-4 accent-primary"
                  checked={attention}
                  onChange={(e) => setAttention(e.target.checked)}
                />{" "}
                Only include employees who need attention
              </label>
            </>
          )}
          {error && <ErrorNotice error={error} />}
          <Button type="submit" busy={busy}>
            {mode === "save" ? <Check size={16} /> : <Download size={16} />}
            {mode === "save" ? "Save & start reviewing" : "Download report"}
          </Button>
        </form>
      </Modal>
    </>
  );
}
