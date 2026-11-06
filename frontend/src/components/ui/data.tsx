import { useState, type ReactNode } from "react";
import {
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  ChevronLeft,
  ChevronRight,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Empty } from "@/components/ui/primitives";
import { cn } from "@/utils/cn";
import { display, label } from "@/utils/format";

export interface Column<T> {
  key: keyof T & string;
  title?: string;
  render?: (row: T) => ReactNode;
  /** The API's sort_by value; set it to make the header sortable. */
  sortKey?: string;
}
export interface TableSort {
  by?: string;
  order?: string;
  onChange: (by: string, order: string) => void;
}
// latest and oldest sort by save time whatever the column, so only A to Z and Z to A mark a header.
export function sortState(sort: TableSort, sortKey: string) {
  if (sort.by !== sortKey) return "none";
  if (sort.order === "z_to_a") return "descending";
  return sort.order === "a_to_z" ? "ascending" : "none";
}
export function SortButton({
  title,
  sortKey,
  sort,
}: {
  title: string;
  sortKey: string;
  sort: TableSort;
}) {
  const state = sortState(sort, sortKey);
  const Icon =
    state === "ascending"
      ? ArrowUp
      : state === "descending"
        ? ArrowDown
        : ArrowUpDown;
  return (
    <button
      type="button"
      className={cn("sort-button", state !== "none" && "active")}
      onClick={() =>
        sort.onChange(sortKey, state === "ascending" ? "z_to_a" : "a_to_z")
      }
    >
      {title} <Icon size={11} aria-hidden />
    </button>
  );
}
export function RecordDetails({ value }: { value: unknown }) {
  if (Array.isArray(value)) return <ArrayDetails items={value} />;
  if (value !== null && typeof value === "object")
    return (
      <dl className="record-details">
        {Object.entries(value)
          .filter(([, item]) => item !== null && item !== "")
          .map(([key, item]) => (
            <div key={key}>
              <dt>{label(key)}</dt>
              <dd>
                {item !== null && typeof item === "object" ? (
                  <RecordDetails value={item} />
                ) : (
                  display(item)
                )}
              </dd>
            </div>
          ))}
      </dl>
    );
  return <span>{display(value)}</span>;
}
function ArrayDetails({ items }: { items: unknown[] }) {
  const [page, setPage] = useState(0);
  if (!items.length) return <span className="text-muted-foreground">None</span>;
  if (items.every((item) => item === null || typeof item !== "object"))
    return <span>{display(items)}</span>;
  return (
    <div className="space-y-3">
      {items.slice(page * 20, (page + 1) * 20).map((item, index) => (
        <RecordDetails key={page * 20 + index} value={item} />
      ))}
      {items.length > 20 && (
        <div className="flex items-center gap-3">
          <Button
            variant="secondary"
            disabled={page === 0}
            onClick={() => setPage(page - 1)}
          >
            Previous
          </Button>
          <span>
            {page * 20 + 1}–{Math.min((page + 1) * 20, items.length)} of{" "}
            {items.length}
          </span>
          <Button
            variant="secondary"
            disabled={(page + 1) * 20 >= items.length}
            onClick={() => setPage(page + 1)}
          >
            Next
          </Button>
        </div>
      )}
    </div>
  );
}
export function DataTable<T extends object>({
  rows,
  columns,
  rowKey,
  actions,
  emptyMessage,
  sort,
}: {
  rows: T[];
  columns: Column<T>[];
  rowKey?: (row: T) => string;
  actions?: (row: T) => ReactNode;
  emptyMessage?: string;
  sort?: TableSort;
}) {
  if (!rows.length) return <Empty message={emptyMessage} />;
  return (
    <>
      <div className="data-table relative max-w-full overflow-x-auto rounded-md border border-border">
        <table className="w-full text-left text-xs tabular-nums">
          <thead className="bg-muted/70">
            <tr>
              {columns.map((column) => (
                <th
                  key={column.key}
                  scope="col"
                  aria-sort={
                    sort && column.sortKey
                      ? sortState(sort, column.sortKey)
                      : undefined
                  }
                  className="px-3 py-1.5 text-[10.5px] font-medium whitespace-nowrap text-muted-foreground"
                >
                  {sort && column.sortKey ? (
                    <SortButton
                      title={column.title ?? label(column.key)}
                      sortKey={column.sortKey}
                      sort={sort}
                    />
                  ) : (
                    (column.title ?? label(column.key))
                  )}
                </th>
              ))}
              {actions && (
                <th scope="col" className="px-3 py-1.5">
                  <span className="sr-only">Actions</span>
                </th>
              )}
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {rows.map((row, index) => (
              <tr key={rowKey?.(row) ?? index} className="hover:bg-muted/35">
                {columns.map((column) => (
                  <td
                    key={column.key}
                    className="max-w-sm px-3 py-1.5 leading-5"
                  >
                    {column.render
                      ? column.render(row)
                      : display(row[column.key])}
                  </td>
                ))}
                {actions && (
                  <td className="px-2 py-1">
                    <div className="flex items-center justify-end gap-2 whitespace-nowrap">
                      {actions(row)}
                    </div>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
export function Pagination({
  total,
  limit,
  offset,
  count,
  onChange,
}: {
  total: number;
  limit: number;
  offset: number;
  count: number;
  onChange: (offset: number) => void;
}) {
  if (!total) return null;
  return (
    <div className="mt-2 flex flex-wrap items-center justify-between gap-3 text-xs text-muted-foreground">
      <p aria-live="polite">
        {count
          ? `${offset + 1}–${Math.min(offset + count, total)} of ${total.toLocaleString()}`
          : `0 on this page · ${total.toLocaleString()} total`}
      </p>
      <div className={total > limit || offset > 0 ? "flex gap-2" : "hidden"}>
        <Button
          variant="secondary"
          className="min-h-8 px-2.5 text-xs max-md:min-h-11"
          disabled={offset === 0}
          onClick={() => onChange(Math.max(0, offset - limit))}
        >
          <ChevronLeft className="size-4" />
          Previous
        </Button>
        <Button
          variant="secondary"
          className="min-h-8 px-2.5 text-xs max-md:min-h-11"
          disabled={offset + limit >= total}
          onClick={() => onChange(offset + limit)}
        >
          Next
          <ChevronRight className="size-4" />
        </Button>
      </div>
    </div>
  );
}
