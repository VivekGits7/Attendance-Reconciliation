import { useEffect, useId, useState } from "react";
import { Search, SlidersHorizontal } from "lucide-react";
import { Button } from "@/components/ui/button";
import { ErrorNotice, Field, Input, Select } from "@/components/ui/primitives";
import { rosterApi } from "@/components/roster/Rosterapi";
import { reportApi } from "@/components/reports/Reportsapi";
import { errorMessage } from "@/redux/axios";
import { contract } from "@/types/contract";
import { queryFor } from "@/utils/api";
import { label } from "@/utils/format";
import type { FilterValues, GetPath } from "@/types/contracts";

export function defaults(
  path: GetPath,
  initial: FilterValues = {},
): FilterValues {
  return {
    ...Object.fromEntries(
      (contract[`GET ${path}`]?.filters ?? [])
        .filter((field) => field.default !== undefined)
        .map((field) => [field.name, String(field.default)]),
    ),
    ...initial,
  };
}
export function FilterPanel({
  path,
  value,
  onChange,
}: {
  path: GetPath;
  value: FilterValues;
  onChange: (value: FilterValues) => void;
}) {
  const [draft, setDraft] = useState(value);
  const [error, setError] = useState("");
  const key = JSON.stringify(value);
  useEffect(() => {
    setDraft(value);
    setError("");
  }, [key]);
  const fields = contract[`GET ${path}`]?.filters ?? [];
  const set = (name: string, input: string) =>
    setDraft((previous) => ({ ...previous, [name]: input }));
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
    if (field.options || field.type === "boolean")
      return (
        <Select
          value={draft[name] ?? ""}
          onChange={(event) => set(name, event.target.value)}
        >
          <option value="">All / default</option>
          {field.type === "boolean" ? (
            <>
              <option value="true">Yes</option>
              <option value="false">No</option>
            </>
          ) : (
            field.options?.map((option) => (
              <option key={option} value={option}>
                {label(option)}
              </option>
            ))
          )}
        </Select>
      );
    return (
      <Input
        className={name === "search" ? "pl-9" : undefined}
        value={draft[name] ?? ""}
        onChange={(event) => set(name, event.target.value)}
        type={
          field.format === "date"
            ? "date"
            : field.type === "integer"
              ? "number"
              : "text"
        }
        min={field.min}
        max={field.max}
        minLength={field.minLength}
        maxLength={field.maxLength}
        placeholder={
          name === "search"
            ? "Type to search…"
            : field.format === "uuid"
              ? "Record UUID"
              : "All"
        }
      />
    );
  };
  const primary = fields.filter((field) => field.name === "search");
  const advanced = fields.filter(
    (field) => field.name !== "search" && field.name !== "offset",
  );
  return (
    <form
      className="resource-filters"
      onSubmit={(event) => {
        event.preventDefault();
        try {
          const next = { ...draft, offset: "0" };
          queryFor(path, next);
          setError("");
          onChange(next);
        } catch (reason) {
          setError(errorMessage(reason));
        }
      }}
    >
      <div className="resource-filter-toolbar">
        {primary.map((field) => (
          <label className="search-control" key={field.name}>
            <Search size={16} />
            <span className="sr-only">Search records</span>
            {inputFor(field.name)}
          </label>
        ))}
        {advanced.length > 0 && (
          <details className="resource-more-filters">
            <summary>
              <SlidersHorizontal size={15} /> Filters & sorting
            </summary>
            <div className="resource-filter-fields">
              {advanced.map((field) => (
                <Field
                  key={field.name}
                  label={
                    field.name === "limit" ? "Rows per page" : label(field.name)
                  }
                >
                  {inputFor(field.name)}
                </Field>
              ))}
            </div>
          </details>
        )}
        <Button type="submit" variant="secondary">
          Apply
        </Button>
        <Button
          variant="ghost"
          onClick={() => {
            const next = defaults(
              path,
              Object.fromEntries(fields.map((field) => [field.name, ""])),
            );
            for (const field of fields)
              if (field.default !== undefined)
                next[field.name] = String(field.default);
            setDraft(next);
            setError("");
            onChange(next);
          }}
        >
          Reset
        </Button>
      </div>
      {error && <ErrorNotice error={error} />}
    </form>
  );
}

export function ManagerInput({
  value,
  onChange,
  scope = {},
  compact = false,
}: {
  value: string;
  onChange: (value: string) => void;
  scope?: FilterValues;
  compact?: boolean;
}) {
  const id = useId();
  const [names, setNames] = useState<string[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const key = JSON.stringify({
    value,
    as_of: scope.as_of,
    date_from: scope.date_from,
    date_to: scope.date_to,
    report_id: scope.report_id,
  });
  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(async () => {
      setLoading(true);
      setError("");
      try {
        const search = value || undefined;
        if (scope.report_id) {
          const response = await reportApi.managers(
            { report_id: scope.report_id, search, limit: 100, offset: 0 },
            controller.signal,
          );
          if (!controller.signal.aborted)
            setNames(response.data.map((row) => row.manager_name));
        } else {
          const period =
            scope.date_from && scope.date_to
              ? { date_from: scope.date_from, date_to: scope.date_to }
              : { as_of: scope.as_of || undefined };
          const response = await rosterApi.managers(
            { ...period, search, limit: 100, offset: 0 },
            controller.signal,
          );
          if (!controller.signal.aborted)
            setNames(response.data.map((row) => row.manager_name));
        }
      } catch (reason) {
        if (!controller.signal.aborted) setError(errorMessage(reason));
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }, 250);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [key]);
  return (
    <div>
      <Input
        list={id}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        placeholder={
          compact ? "All reporting managers" : "Search manager names…"
        }
        autoComplete="off"
        maxLength={200}
      />
      <datalist id={id}>
        {names.map((name) => (
          <option key={name} value={name} />
        ))}
      </datalist>
      {(!compact || error) && (
        <span className="mt-1 block text-xs font-normal text-muted-foreground">
          {loading
            ? "Finding managers…"
            : error ||
              "Type part of a name, then select a manager. Unassigned includes blank managers."}
        </span>
      )}
    </div>
  );
}
