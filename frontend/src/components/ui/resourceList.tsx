import type { ReactNode } from "react";
import { useSearchParams } from "react-router-dom";
import { useResource } from "@/hooks/useResource";
import { defaults, FilterPanel, PINNED_LABEL } from "@/components/ui/filters";
import { Card, ErrorNotice, Loading } from "@/components/ui/primitives";
import { DataTable, Pagination, type Column } from "@/components/ui/data";
import { queryFor } from "@/utils/api";
import type {
  FilterValues,
  GetPath,
  GetResponse,
  Query,
} from "@/types/contracts";

export function useFilters(
  path: GetPath,
  namespace: string,
  initial: FilterValues = {},
) {
  const [params, setParams] = useSearchParams();
  const query = defaults(path, {
    ...initial,
    ...Object.fromEntries(
      [...params.entries()]
        .filter(([key]) => key.startsWith(`${namespace}.`))
        .map(([key, value]) => [key.slice(namespace.length + 1), value]),
    ),
  });
  const setQuery = (values: FilterValues) =>
    setParams(
      (previous) => {
        const next = new URLSearchParams(previous);
        [...next.keys()]
          .filter((key) => key.startsWith(`${namespace}.`))
          .forEach((key) => next.delete(key));
        Object.entries(values).forEach(([key, value]) => {
          next.set(`${namespace}.${key}`, value);
        });
        return next;
      },
      { replace: true },
    );
  return [query, setQuery] as const;
}
export function usePinnedFilter(namespace: string) {
  const [, setParams] = useSearchParams();
  return (name: string, value: string, caption: string) =>
    setParams(
      (previous) => {
        const next = new URLSearchParams(previous);
        next.set(`${namespace}.${name}`, value);
        next.set(`${namespace}.${name}${PINNED_LABEL}`, caption);
        next.set(`${namespace}.offset`, "0");
        return next;
      },
      { replace: true },
    );
}
interface PageResult<T> {
  rows: T[];
  total: number;
  limit: number;
  offset: number;
  meta?: ReactNode;
}
export function ResourceList<P extends GetPath, T extends object>({
  path,
  namespace,
  title,
  loader,
  select,
  columns,
  actions,
  rowKey,
  revision = 0,
  initial,
}: {
  path: P;
  namespace: string;
  title: string;
  loader: (query: Query<P>, signal: AbortSignal) => Promise<GetResponse<P>>;
  select: (response: GetResponse<P>) => PageResult<T>;
  columns: Column<T>[];
  actions?: (row: T, refresh: () => void) => ReactNode;
  rowKey?: (row: T) => string;
  revision?: number;
  initial?: FilterValues;
}) {
  const [query, setQuery] = useFilters(path, namespace, initial);
  const resource = useResource(
    (signal) => loader(queryFor(path, query), signal),
    JSON.stringify(query) + revision,
  );
  const result = resource.data ? select(resource.data) : undefined;
  return (
    <>
      <FilterPanel path={path} value={query} onChange={setQuery} />
      <Card
        title={title}
        subtitle={result?.meta}
        dense
        className="resource-list-card rounded-none border-0 p-0 shadow-none sm:p-0"
      >
        {resource.loading ? (
          <Loading />
        ) : resource.error ? (
          <ErrorNotice error={resource.error} retry={resource.refresh} />
        ) : (
          result && (
            <>
              <DataTable
                rows={result.rows}
                columns={columns}
                rowKey={rowKey}
                actions={
                  actions ? (row) => actions(row, resource.refresh) : undefined
                }
              />
              <Pagination
                total={result.total}
                limit={result.limit}
                offset={result.offset}
                count={result.rows.length}
                onChange={(offset) =>
                  setQuery({ ...query, offset: String(offset) })
                }
              />
            </>
          )
        )}
      </Card>
    </>
  );
}
