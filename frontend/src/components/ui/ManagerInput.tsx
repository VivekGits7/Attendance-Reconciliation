import { rosterApi } from "@/components/roster/Rosterapi";
import { reportApi } from "@/components/reports/Reportsapi";
import { SearchSelect } from "@/components/ui/SearchSelect";
import { queryFor } from "@/utils/api";
import type { FilterValues } from "@/types/contracts";

export function ManagerInput({
  value,
  onChange,
  scope = {},
  compact = false,
  disabled = false,
}: {
  value: string;
  onChange: (value: string) => void;
  scope?: FilterValues;
  compact?: boolean;
  disabled?: boolean;
}) {
  const load = async (search: string, offset: number, signal: AbortSignal) => {
    const response = scope.report_id
      ? await reportApi.managers(
          { report_id: scope.report_id, search: search || undefined, limit: 100, offset },
          signal,
        )
      : await rosterApi.managers(
          queryFor("/api/roster/managers", {
            ...(scope.date_from || scope.date_to
              ? { date_from: scope.date_from ?? "", date_to: scope.date_to ?? "" }
              : { as_of: scope.as_of ?? "" }),
            search,
            limit: "100",
            offset: String(offset),
          }),
          signal,
        );
    return {
      options: response.data.map((row) => ({ value: row.manager_name, label: row.manager_name })),
      total: response.total,
    };
  };
  return (
    <SearchSelect
      value={value}
      disabled={disabled}
      emptyLabel="All reporting managers"
      ariaLabel={compact ? "Reporting manager" : "Filter by manager"}
      searchPlaceholder="Search manager names…"
      noun={["manager", "managers"]}
      emptyText="No managers in this period."
      scopeKey={JSON.stringify([scope.as_of, scope.date_from, scope.date_to, scope.report_id])}
      load={load}
      onSelect={(option) => onChange(option?.value ?? "")}
    />
  );
}
