import { useState, type ReactNode } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { Modal } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Empty } from "@/components/ui/primitives";
import { display, label } from "@/utils/format";

export interface Column<T> {
  key: keyof T & string;
  title?: string;
  render?: (row: T) => ReactNode;
}
export function RecordDetails({ value }: { value: unknown }) {
  if (Array.isArray(value)) return <ArrayDetails items={value} />;
  if (value !== null && typeof value === "object")
    return (
      <dl className="grid gap-3">
        {Object.entries(value).map(([key, item]) => (
          <div
            key={key}
            className="grid gap-1 rounded-lg border border-border p-3 sm:grid-cols-[190px_1fr]"
          >
            <dt className="text-sm font-medium text-muted-foreground">
              {label(key)}
            </dt>
            <dd className="min-w-0 break-words text-sm">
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
}: {
  rows: T[];
  columns: Column<T>[];
  rowKey?: (row: T) => string;
  actions?: (row: T) => ReactNode;
  emptyMessage?: string;
}) {
  const [selected, setSelected] = useState<T | null>(null);
  if (!rows.length) return <Empty message={emptyMessage} />;
  return (
    <>
      <div className="relative max-w-full overflow-x-auto rounded-lg border border-border">
        <table className="w-full text-left text-sm">
          <thead className="bg-muted/70">
            <tr>
              {columns.map((column) => (
                <th
                  key={column.key}
                  scope="col"
                  className="px-4 py-3 font-medium whitespace-nowrap text-muted-foreground"
                >
                  {column.title ?? label(column.key)}
                </th>
              ))}
              <th scope="col" className="px-4 py-3">
                <span className="sr-only">Actions</span>
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {rows.map((row, index) => (
              <tr key={rowKey?.(row) ?? index} className="hover:bg-muted/35">
                {columns.map((column) => (
                  <td key={column.key} className="max-w-sm px-4 py-3 leading-6">
                    {column.render
                      ? column.render(row)
                      : display(row[column.key])}
                  </td>
                ))}
                <td className="px-3 py-2">
                  <div className="flex items-center gap-2 whitespace-nowrap">
                    {actions?.(row)}
                    <Button variant="ghost" onClick={() => setSelected(row)}>
                      Details
                    </Button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Modal
        open={selected !== null}
        onOpenChange={(open) => {
          if (!open) setSelected(null);
        }}
        title="Record details"
        description="All the information stored for this record."
      >
        {selected && <RecordDetails value={selected} />}
      </Modal>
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
  return (
    <div className="mt-4 flex flex-wrap items-center justify-between gap-3 text-sm text-muted-foreground">
      <p aria-live="polite">
        {count
          ? `${offset + 1}–${Math.min(offset + count, total)} of ${total.toLocaleString()}`
          : `0 on this page · ${total.toLocaleString()} total`}
      </p>
      <div className="flex gap-2">
        <Button
          variant="secondary"
          disabled={offset === 0}
          onClick={() => onChange(Math.max(0, offset - limit))}
        >
          <ChevronLeft className="size-4" />
          Previous
        </Button>
        <Button
          variant="secondary"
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
