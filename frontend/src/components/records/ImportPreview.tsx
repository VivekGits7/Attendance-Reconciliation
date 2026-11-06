import type { ReactNode } from "react";
import { WeekStrip } from "@/components/roster/WeekStrip";
import { cn } from "@/utils/cn";
import type { Schema } from "@/types/contracts";

type RosterPreview = Schema<"RosterPreviewData">;
type PunchPreview = Schema<"PunchPreviewData">;
type Issue = Schema<"FileIssueData">;

const FIELD_LABELS: Record<string, string> = {
  employee_name: "Name",
  manager_name: "Manager",
  base_location: "Base location",
  office_location: "Office",
  office_days: "Office days",
  leader: "Leader",
  department: "Department",
  category: "Category",
  business_unit: "BU",
  level: "Level",
  remarks: "Remarks",
};

const longDate = (value?: string | null) =>
  value
    ? new Date(`${value}T00:00:00`).toLocaleDateString("en-IN", {
        day: "numeric",
        month: "short",
        year: "numeric",
      })
    : "—";
const clock = (value?: string | null) =>
  value
    ? new Date(value).toLocaleTimeString("en-IN", {
        hour: "2-digit",
        minute: "2-digit",
      })
    : "—";
const span = (first?: string | null, last?: string | null) =>
  first && last
    ? `${clock(first)} – ${clock(last)}`
    : first || last
      ? clock(first || last)
      : "No punch";

function Stats({
  items,
}: {
  items: {
    label: string;
    value: number | string;
    tone?: "good" | "warning" | "danger";
  }[];
}) {
  return (
    <dl className="preview-stats">
      {items.map((item) => (
        <div key={item.label} className={cn("preview-stat", item.tone)}>
          <dt>{item.label}</dt>
          <dd>
            {typeof item.value === "number"
              ? item.value.toLocaleString()
              : item.value}
          </dd>
        </div>
      ))}
    </dl>
  );
}

function Section({
  title,
  count,
  tone,
  note,
  children,
}: {
  title: string;
  count?: number;
  tone?: "warning" | "danger";
  note?: string;
  children: ReactNode;
}) {
  return (
    <section className="preview-section">
      <h4>
        {title}
        {count !== undefined && (
          <span className={cn("preview-count", tone)}>{count}</span>
        )}
      </h4>
      {note && <p>{note}</p>}
      {children}
    </section>
  );
}

function Table({ headers, rows }: { headers: string[]; rows: ReactNode[][] }) {
  return (
    <div className="preview-table-wrap">
      <table className="preview-table">
        <thead>
          <tr>
            {headers.map((header) => (
              <th key={header} scope="col">
                {header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, index) => (
            <tr key={index}>
              {row.map((cell, position) => (
                <td key={position}>{cell}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Issues({
  title,
  issues,
  total,
  tone,
  note,
}: {
  title: string;
  issues: Issue[];
  total?: number;
  tone: "warning" | "danger";
  note?: string;
}) {
  if (!issues.length) return null;
  return (
    <Section
      title={title}
      count={total ?? issues.length}
      tone={tone}
      note={
        total && total > issues.length
          ? `Showing the first ${issues.length} of ${total}. Fix these and preview again to see the rest.`
          : note
      }
    >
      <Table
        headers={["Sheet", "Row", "Column", "What to check"]}
        rows={issues.map((issue) => [
          issue.sheet ?? "—",
          issue.row ?? "—",
          issue.column ?? "—",
          issue.message,
        ])}
      />
    </Section>
  );
}

function RosterView({ data }: { data: RosterPreview }) {
  const { added, removed, changed } = data.changes;
  const changeRows = [
    ...added.map((item) => [
      "Added",
      item.employee_code,
      item.employee_name,
      "New to the roster",
    ]),
    ...removed.map((item) => [
      "Removed",
      item.employee_code,
      item.employee_name,
      "Not in this file",
    ]),
    ...changed.map((item) => [
      "Changed",
      item.employee_code,
      item.employee_name,
      item.fields.map((field) => FIELD_LABELS[field] ?? field).join(", "),
    ]),
  ];
  return (
    <>
      {data.duplicate && (
        <p className="preview-meta">
          <span className="preview-flag">Same as the current roster</span>
        </p>
      )}
      <Stats
        items={[
          { label: "Employees", value: data.employee_count },
          { label: "Managers", value: data.manager_count },
          { label: "Not scheduled", value: data.not_scheduled_count },
          {
            label: "Rows left out",
            value: data.error_count,
            tone: data.error_count ? "danger" : "good",
          },
          {
            label: "Worth checking",
            value: data.warning_count,
            tone: data.warning_count ? "warning" : undefined,
          },
        ]}
      />
      <Issues
        title="Rows left out"
        issues={data.errors}
        total={data.error_count}
        tone="danger"
        note="Saving keeps the other rows. Fix these in the file to include them."
      />
      <Issues
        title="Worth checking"
        issues={data.warnings}
        total={data.warning_count}
        tone="warning"
        note="These won't block saving."
      />
      <Section
        title="Changes from the current roster"
        count={changeRows.length}
        note={
          changeRows.length
            ? undefined
            : data.changes.baseline_version_id
              ? "No employee changes compared with the current roster."
              : "This is the first roster, so every employee is new."
        }
      >
        {changeRows.length > 0 && (
          <Table
            headers={["Change", "Code", "Employee", "What changed"]}
            rows={changeRows.map(([kind, ...rest]) => [
              <span className={cn("preview-kind", kind.toLowerCase())}>
                {kind}
              </span>,
              ...rest,
            ])}
          />
        )}
      </Section>
      <Section title="Employees in this file" count={data.employees.length}>
        <Table
          headers={[
            "Code",
            "Employee",
            "Reporting manager",
            "Office",
            "Office days",
          ]}
          rows={data.employees.map((employee) => [
            employee.employee_code,
            employee.employee_name,
            employee.manager_name ?? "Unassigned",
            employee.office_location,
            <WeekStrip days={employee.office_days} />,
          ])}
        />
      </Section>
    </>
  );
}

function PunchView({ data }: { data: PunchPreview }) {
  return (
    <>
      <p className="preview-meta">
        {longDate(data.date_from)} to {longDate(data.date_to)}
        {data.duplicate_file && (
          <span className="preview-flag">Imported before</span>
        )}
      </p>
      <Stats
        items={[
          { label: "Rows in file", value: data.source_rows },
          { label: "Employee days", value: data.records },
          {
            label: "New days",
            value: data.to_add,
            tone: data.to_add ? "good" : undefined,
          },
          {
            label: "Updates",
            value: data.to_update,
            tone: data.to_update ? "warning" : undefined,
          },
          { label: "Duplicates skipped", value: data.to_skip },
          { label: "Weekend days", value: data.weekend_rows },
          { label: "Days with one swipe", value: data.single_punch_days },
          {
            label: "Errors",
            value: data.error_count,
            tone: data.error_count ? "danger" : "good",
          },
        ]}
      />
      {data.merged_rows > 0 && (
        <p className="preview-note">
          {data.merged_rows} rows were merged into the same employee day. The
          earliest and latest swipe are kept.
        </p>
      )}
      <Issues
        title="Errors to fix"
        issues={data.errors}
        total={data.error_count}
        tone="danger"
      />
      {data.conflicts.length > 0 && (
        <Section
          title="Swipe times that will change"
          count={data.to_update}
          tone="warning"
          note="Approving replaces the saved times with the times in this file."
        >
          <Table
            headers={["Code", "Date", "Saved now", "From this file"]}
            rows={data.conflicts.map((item) => [
              item.employee_code,
              longDate(item.attendance_date),
              span(item.saved_first, item.saved_last),
              <strong>{span(item.incoming_first, item.incoming_last)}</strong>,
            ])}
          />
        </Section>
      )}
      {data.unmatched.length > 0 && (
        <Section
          title="Codes not on the roster"
          count={data.unmatched.length}
          note="These swipes are saved but count toward nobody's attendance until the code is on the roster."
        >
          <Table
            headers={["Code", "Name on card", "Days with swipes"]}
            rows={data.unmatched.map((item) => [
              item.employee_code,
              item.card_name ?? "—",
              item.days,
            ])}
          />
        </Section>
      )}
      {data.roster_without_swipes.length > 0 && (
        <Section
          title="On the roster with no swipes in this file"
          count={data.roster_without_swipes.length}
          note="These people show as a roster gap if they have rostered days in the period."
        >
          <Table
            headers={["Code", "Employee"]}
            rows={data.roster_without_swipes.map((item) => [
              item.employee_code,
              item.employee_name,
            ])}
          />
        </Section>
      )}
    </>
  );
}

export function ImportPreview(
  props:
    | { kind: "roster"; data: RosterPreview }
    | { kind: "punches"; data: PunchPreview },
) {
  return (
    <div className="import-preview">
      {props.kind === "roster" ? (
        <RosterView data={props.data} />
      ) : (
        <PunchView data={props.data} />
      )}
    </div>
  );
}
