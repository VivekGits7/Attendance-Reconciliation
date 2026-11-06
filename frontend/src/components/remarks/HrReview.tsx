import { useState } from "react";
import { Pencil, Plus, Trash2 } from "lucide-react";
import { reportApi } from "@/components/reports/Reportsapi";
import { remarkApi } from "@/components/remarks/Remarksapi";
import { RemarkDecisionDialog } from "@/components/remarks/RemarkDecisionDialog";
import {
  CATEGORY_LABELS,
  KEYWORD_OPTIONS,
  REVIEW_LABELS,
  rosterMonthOf,
} from "@/components/remarks/remarkLabels";
import { Button } from "@/components/ui/button";
import { DataTable, Pagination } from "@/components/ui/data";
import { Modal } from "@/components/ui/dialog";
import { Dropdown } from "@/components/ui/Dropdown";
import { ErrorNotice, Field, Input, Loading } from "@/components/ui/primitives";
import { useFilters } from "@/components/ui/resourceList";
import { FilterPanel, PAGE_SIZE } from "@/components/ui/filters";
import { TabView } from "@/components/ui/tabs";
import { useResource } from "@/hooks/useResource";
import { errorMessage } from "@/redux/axios";
import { queryFor } from "@/utils/api";
import { showToast } from "@/utils/toast";
import type { FilterValues, Schema } from "@/types/contracts";

function Remarks({
  scope,
  revision,
  onChanged,
}: {
  scope: FilterValues;
  revision: number;
  onChanged: () => void;
}) {
  const [filters, setFilters] = useFilters("/api/remarks", "remarks", {
    needs_review: "true",
  });
  const [deciding, setDeciding] = useState<Schema<"RemarkItem"> | null>(null);
  const month = rosterMonthOf(scope.date_from);
  const query = { ...filters, roster_month: month };
  const resource = useResource(
    (signal) => remarkApi.list(queryFor("/api/remarks", query), signal),
    JSON.stringify(query) + revision,
  );
  const result = resource.data;
  const reviewOnly = filters.needs_review === "true";
  return (
    <div className="resource-list">
      <FilterPanel
        path="/api/remarks"
        value={filters}
        onChange={setFilters}
        hidden={["roster_month"]}
      />
      <p className="resource-meta">
        {new Date(`${month}T00:00:00`).toLocaleDateString("en-IN", {
          month: "long",
          year: "numeric",
        })}{" "}
        roster, from the period above
      </p>
      {resource.loading ? (
        <Loading rows={Number(filters.limit) || 10} />
      ) : resource.error ? (
        <ErrorNotice error={resource.error} retry={resource.refresh} />
      ) : (
        result && (
          <>
            <DataTable
              rows={result.data}
              rowKey={(row) => row.employee_code}
              sort={{
                by: filters.sort_by,
                order: filters.sort_order,
                onChange: (by, order) =>
                  setFilters({
                    ...filters,
                    sort_by: by,
                    sort_order: order,
                    offset: "0",
                  }),
              }}
              emptyMessage={
                reviewOnly
                  ? "Nothing needs review for this roster month. Remarks the system can't read appear here."
                  : "No remarks in this month's roster. HR writes them in the Remarks column before upload."
              }
              columns={[
                {
                  key: "employee_name",
                  title: "Employee",
                  sortKey: "employee_name",
                  render: (row) => (
                    <span className="person-cell">
                      <strong>{row.employee_name}</strong>
                      <small>{row.employee_code}</small>
                    </span>
                  ),
                },
                {
                  key: "manager_name",
                  title: "Manager",
                  sortKey: "manager_name",
                },
                { key: "remark", title: "Remark" },
                {
                  key: "category",
                  title: "Read as",
                  render: (row) =>
                    row.category ? CATEGORY_LABELS[row.category] : "—",
                },
                {
                  key: "keyword",
                  title: "Keyword",
                  render: (row) =>
                    row.overridden ? "HR decision" : (row.keyword ?? "—"),
                },
                {
                  key: "excused_dates",
                  title: "Days excused",
                  sortKey: "excused_days",
                  render: (row) => row.excused_dates.length,
                },
                {
                  key: "needs_review",
                  title: "Status",
                  render: (row) =>
                    row.review_reason ? (
                      <span className="status-open">
                        {REVIEW_LABELS[row.review_reason]}
                      </span>
                    ) : (
                      <span className="muted-value">Settled</span>
                    ),
                },
              ]}
              actions={(row) => (
                <button
                  type="button"
                  className="table-link"
                  onClick={() => setDeciding(row)}
                >
                  Decide
                </button>
              )}
            />
            <Pagination
              total={result.total}
              limit={result.limit}
              offset={result.offset}
              count={result.data.length}
              onChange={(offset) =>
                setFilters({ ...filters, offset: String(offset) })
              }
            />
          </>
        )
      )}
      {deciding && (
        <RemarkDecisionDialog
          employeeCode={deciding.employee_code}
          employeeName={deciding.employee_name}
          remark={deciding.remark}
          rosterMonth={month}
          initialCategory={deciding.category}
          initialDates={deciding.overridden ? deciding.excused_dates : []}
          close={() => setDeciding(null)}
          onSaved={onChanged}
        />
      )}
    </div>
  );
}

type Keyword = Schema<"RemarkKeywordData">;

function KeywordDialog({
  keyword,
  close,
  onSaved,
}: {
  keyword: Keyword;
  close: () => void;
  onSaved: () => void;
}) {
  const [text, setText] = useState(keyword.keyword);
  const [category, setCategory] = useState(keyword.category);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  return (
    <Modal
      open
      size="sm"
      onOpenChange={(open) => {
        if (!open && !busy) close();
      }}
      title="Edit keyword"
      description="Live reports use the change straight away. Saved reports stay as they are."
    >
      <form
        className="space-y-3"
        onSubmit={async (event) => {
          event.preventDefault();
          setBusy(true);
          setError("");
          try {
            const response = await remarkApi.editKeyword(
              keyword.remark_keyword_id,
              { keyword: text.trim(), category },
            );
            showToast(response.message);
            onSaved();
            close();
          } catch (reason) {
            setError(errorMessage(reason));
          } finally {
            setBusy(false);
          }
        }}
      >
        <Field label="Keyword">
          <Input
            required
            maxLength={100}
            value={text}
            onChange={(event) => setText(event.target.value)}
          />
        </Field>
        <Field label="Meaning">
          <Dropdown
            ariaLabel="Meaning"
            value={category}
            onChange={(value) => setCategory(value as Keyword["category"])}
            options={KEYWORD_OPTIONS}
          />
        </Field>
        {error && <ErrorNotice error={error} />}
        <div className="dialog-actions">
          <Button type="submit" busy={busy}>
            Save keyword
          </Button>
        </div>
      </form>
    </Modal>
  );
}

function Keywords({ onChanged }: { onChanged: () => void }) {
  const resource = useResource(
    (signal) => remarkApi.keywords(signal),
    "keywords",
  );
  const [text, setText] = useState("");
  const [category, setCategory] = useState<Keyword["category"]>("leave");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [editing, setEditing] = useState<Keyword | null>(null);
  const [removing, setRemoving] = useState<Keyword | null>(null);
  const changed = () => {
    resource.refresh();
    onChanged();
  };
  return (
    <div className="resource-list">
      <form
        className="keyword-form"
        onSubmit={async (event) => {
          event.preventDefault();
          setBusy(true);
          setError("");
          try {
            const response = await remarkApi.addKeyword({
              keyword: text.trim(),
              category,
            });
            showToast(response.message);
            setText("");
            changed();
          } catch (reason) {
            setError(errorMessage(reason));
          } finally {
            setBusy(false);
          }
        }}
      >
        <label>
          New keyword
          <Input
            required
            maxLength={100}
            placeholder="e.g. a client name"
            value={text}
            onChange={(event) => setText(event.target.value)}
          />
        </label>
        <label>
          Meaning
          <Dropdown
            ariaLabel="Meaning of the new keyword"
            value={category}
            onChange={(value) => setCategory(value as Keyword["category"])}
            options={KEYWORD_OPTIONS}
          />
        </label>
        <Button type="submit" variant="secondary" busy={busy}>
          <Plus size={16} /> Add keyword
        </Button>
      </form>
      <p className="resource-meta">
        Keywords match whole words and ignore case and punctuation.
      </p>
      {error && !removing && <ErrorNotice error={error} />}
      {resource.loading ? (
        <Loading rows={8} />
      ) : resource.error ? (
        <ErrorNotice error={resource.error} retry={resource.refresh} />
      ) : (
        <DataTable
          rows={resource.data?.data ?? []}
          rowKey={(row) => row.remark_keyword_id}
          columns={[
            { key: "keyword", title: "Keyword" },
            {
              key: "category",
              title: "Meaning",
              render: (row) => CATEGORY_LABELS[row.category],
            },
          ]}
          actions={(row) => (
            <>
              <Button
                variant="ghost"
                aria-label={`Edit ${row.keyword}`}
                onClick={() => setEditing(row)}
              >
                <Pencil size={15} />
              </Button>
              <Button
                variant="ghost"
                aria-label={`Remove ${row.keyword}`}
                onClick={() => {
                  setError("");
                  setRemoving(row);
                }}
              >
                <Trash2 size={15} />
              </Button>
            </>
          )}
        />
      )}
      {editing && (
        <KeywordDialog
          keyword={editing}
          close={() => setEditing(null)}
          onSaved={changed}
        />
      )}
      <Modal
        size="sm"
        open={Boolean(removing)}
        onOpenChange={(open) => {
          if (!open && !busy) setRemoving(null);
        }}
        title="Remove this keyword?"
        description="Remarks that only matched it go back to the review list."
      >
        {removing && (
          <div className="space-y-3">
            <p className="text-sm font-medium">{removing.keyword}</p>
            {error && <ErrorNotice error={error} />}
            <div className="dialog-actions">
              <Button
                variant="danger"
                busy={busy}
                onClick={async () => {
                  setBusy(true);
                  setError("");
                  try {
                    await remarkApi.removeKeyword(removing.remark_keyword_id);
                    showToast("Keyword removed");
                    setRemoving(null);
                    changed();
                  } catch (reason) {
                    setError(errorMessage(reason));
                  } finally {
                    setBusy(false);
                  }
                }}
              >
                Remove keyword
              </Button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}

function DataErrors({
  scope,
  revision,
}: {
  scope: FilterValues;
  revision: number;
}) {
  const [offset, setOffset] = useState(0);
  const query = { ...scope, limit: PAGE_SIZE, offset: String(offset) };
  const resource = useResource(
    (signal) =>
      reportApi.dataErrors(queryFor("/api/reports/data-errors", query), signal),
    JSON.stringify(query) + revision,
  );
  const result = resource.data;
  if (resource.loading) return <Loading rows={Number(PAGE_SIZE)} />;
  if (resource.error)
    return <ErrorNotice error={resource.error} retry={resource.refresh} />;
  return result ? (
    <>
      <DataTable
        rows={result.data}
        emptyMessage="No data errors for this period. Rosters saved before this check was added show nothing here until they are uploaded again."
        columns={[
          { key: "file_name", title: "Roster file" },
          { key: "effective_from", title: "Effective from" },
          { key: "sheet", title: "Sheet" },
          { key: "row", title: "Row" },
          { key: "column", title: "Column" },
          { key: "message", title: "What was found" },
        ]}
      />
      <Pagination
        total={result.total}
        limit={result.limit}
        offset={result.offset}
        count={result.data.length}
        onChange={setOffset}
      />
    </>
  ) : null;
}

export default function HrReview({
  scope,
  revision,
  onChanged,
}: {
  scope: FilterValues;
  revision: number;
  onChanged: () => void;
}) {
  return (
    <section id="review" className="panel">
      <div className="panel-heading">
        <h2>HR review</h2>
        <p>Settle these before saving a period and sending manager packs.</p>
      </div>
      <div className="panel-body">
        <TabView
          tabs={[
            {
              value: "remarks",
              label: "Remarks",
              info: {
                means: "How each roster remark was read, such as leave, remote or onsite, and which days it excuses.",
                use: "Settle everything under Needs review with Decide before you save a period.",
              },
              content: (
                <Remarks
                  scope={scope}
                  revision={revision}
                  onChanged={onChanged}
                />
              ),
            },
            {
              value: "keywords",
              label: "Keywords",
              info: {
                means: "The words that sort a remark into a category, like PL for leave or WFH for remote.",
                use: "Add a word your team writes often, like a client name, so those remarks stop needing review.",
              },
              content: <Keywords onChanged={onChanged} />,
            },
            {
              value: "errors",
              label: "Data errors",
              info: {
                means: "Problems found in roster uploads, like a code listed twice or a row with no office days and no remark.",
                use: "Fix the row in the roster file and upload it again.",
              },
              content: <DataErrors scope={scope} revision={revision} />,
            },
          ]}
        />
      </div>
    </section>
  );
}
