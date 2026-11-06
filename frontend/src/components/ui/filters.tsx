import { useId, useState } from "react";
import { useAutoFilters } from "@/hooks/useAutoFilters";
import { Search, SlidersHorizontal } from "lucide-react";
import { Button } from "@/components/ui/button";
import { ErrorNotice, Input } from "@/components/ui/primitives";
import { Dropdown, type DropdownOption } from "@/components/ui/Dropdown";
import { ManagerInput } from "@/components/ui/ManagerInput";
import { DatePicker } from "@/components/ui/DatePicker";
import { contract } from "@/types/contract";
import { queryFor } from "@/utils/api";
import { label } from "@/utils/format";
import { cn } from "@/utils/cn";
import type { FilterValues, GetPath } from "@/types/contracts";

export { ManagerInput } from "@/components/ui/ManagerInput";

// Lists open and reset to 10 rows, whatever the API defaults to. The Non-compliance
// table sets its own 25 through EMPLOYEE_DEFAULTS.
export const PAGE_SIZE = "10";

export function defaults(
  path: GetPath,
  initial: FilterValues = {},
): FilterValues {
  const fields = contract[`GET ${path}`]?.filters ?? [];
  return {
    ...Object.fromEntries(
      fields
        .filter((field) => field.default !== undefined)
        .map((field) => [field.name, String(field.default)]),
    ),
    ...(fields.some((field) => field.name === "limit")
      ? { limit: PAGE_SIZE }
      : {}),
    ...initial,
  };
}
type FilterField = NonNullable<
  (typeof contract)[keyof typeof contract]["filters"]
>[number];

export function FilterPanel({
  path,
  value,
  onChange,
  hidden = [],
}: {
  path: GetPath;
  value: FilterValues;
  onChange: (value: FilterValues) => void;
  /** Params the page sets itself, so they get no field. */
  hidden?: string[];
}) {
  const {
    draft,
    error,
    update,
    updateField: set,
  } = useAutoFilters(value, onChange, (next) => {
    queryFor(path, next);
  });
  const fields = (contract[`GET ${path}`]?.filters ?? []).filter(
    (field) => !hidden.includes(field.name),
  );
  const inputFor = (name: string) => {
    const field = fields.find((item) => item.name === name)!;
    if (name === "manager_name")
      return (
        <ManagerInput
          value={draft[name] ?? ""}
          onChange={(input) => set(name, input)}
          scope={draft}
        />
      );
    if (field.format === "date")
      return (
        <DatePicker
          ariaLabel={label(name)}
          value={draft[name] ?? ""}
          min={name === "date_to" ? draft.date_from : undefined}
          max={name === "date_from" ? draft.date_to : undefined}
          range={
            "date_from" in draft || "date_to" in draft
              ? [draft.date_from, draft.date_to]
              : undefined
          }
          placeholder="Any date"
          onChange={(input) => set(name, input)}
        />
      );
    if (field.options || field.type === "boolean" || name === "limit")
      return (
        <Dropdown
          ariaLabel={fieldLabel(name)}
          value={draft[name] ?? ""}
          onChange={(input) => set(name, input)}
          options={optionsFor(field, draft[name])}
        />
      );
    return (
      <Input
        className={name === "search" ? "pl-9" : undefined}
        value={draft[name] ?? ""}
        onChange={(event) => set(name, event.target.value, true)}
        type={field.type === "integer" ? "number" : "text"}
        min={field.min}
        max={field.max}
        minLength={field.minLength}
        maxLength={field.maxLength}
        placeholder={
          name === "search"
            ? "Search…"
            : field.format === "uuid"
              ? "Record UUID"
              : "All"
        }
      />
    );
  };
  const primary = fields.filter((field) => field.name === "search");
  const advanced = fields.filter(
    (field) =>
      field.name !== "search" &&
      field.name !== "offset" &&
      field.format !== "uuid",
  );
  const pinned = fields.filter(
    (field) => field.format === "uuid" && draft[field.name],
  );
  const [showFilters, setShowFilters] = useState(false);
  const filtersId = useId();
  return (
    <div className="resource-filters">
      <div className="resource-filter-toolbar">
        {primary.map((field) => (
          <label className="search-control" key={field.name}>
            <Search size={16} />
            <span className="sr-only">Search records</span>
            {inputFor(field.name)}
          </label>
        ))}
        {advanced.length > 0 && (
          <button
            type="button"
            className={cn("table-filters-toggle", showFilters && "active")}
            aria-expanded={showFilters}
            aria-controls={filtersId}
            onClick={() => setShowFilters(!showFilters)}
          >
            <SlidersHorizontal size={15} /> Filters & sorting
          </button>
        )}
        <Button
          variant="ghost"
          className="resource-reset"
          onClick={() => {
            const next = defaults(
              path,
              Object.fromEntries(
                fields.flatMap((field) => [
                  [field.name, ""],
                  [`${field.name}${PINNED_LABEL}`, ""],
                ]),
              ),
            );
            for (const field of fields)
              if (field.default !== undefined)
                next[field.name] = String(field.default);
            if (fields.some((field) => field.name === "limit"))
              next.limit = PAGE_SIZE;
            update(next);
          }}
        >
          Reset
        </Button>
        {showFilters && advanced.length > 0 && (
          <div id={filtersId} className="resource-filter-fields">
            {advanced.map((field) => (
              <label key={field.name}>
                {fieldLabel(field.name)}
                {inputFor(field.name)}
              </label>
            ))}
          </div>
        )}
      </div>
      {pinned.map((field) => (
        <div key={field.name} className="pinned-filter" role="status">
          <span>
            {draft[`${field.name}${PINNED_LABEL}`]
              ? `Showing ${draft[`${field.name}${PINNED_LABEL}`]}`
              : `Filtered to one ${label(field.name).replace(/ Id$/, "").toLowerCase()}`}
          </span>
          <button
            type="button"
            className="inline-link"
            onClick={() =>
              update({
                ...draft,
                [field.name]: "",
                [`${field.name}${PINNED_LABEL}`]: "",
                offset: "0",
              })
            }
          >
            Clear
          </button>
        </div>
      ))}
      {error && <ErrorNotice error={error} />}
    </div>
  );
}

const ROW_OPTIONS = [10, 25, 50, 100];
export const PINNED_LABEL = "_label";
const fieldLabel = (name: string) =>
  name === "limit" ? "Rows per page" : label(name);

function optionsFor(field: FilterField, current?: string): DropdownOption[] {
  if (field.name === "limit") {
    const values = ROW_OPTIONS.filter(
      (value) => field.max == null || value <= field.max,
    ).map(String);
    if (current && !values.includes(current)) values.unshift(current);
    return values
      .sort((a, b) => Number(a) - Number(b))
      .map((value) => ({ value, label: value }));
  }
  const empty =
    field.default !== undefined
      ? []
      : [
          {
            value: "",
            label: field.name.startsWith("sort_") ? "Default" : "All",
          },
        ];
  const choices =
    field.type === "boolean"
      ? [
          { value: "true", label: "Yes" },
          { value: "false", label: "No" },
        ]
      : (field.options ?? []).map((option) => ({
          value: String(option),
          label: label(String(option)),
        }));
  return [...empty, ...choices];
}
