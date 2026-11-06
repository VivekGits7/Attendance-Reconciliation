import { useState, type ReactNode } from "react";
import { SlidersHorizontal, X } from "lucide-react";
import { Dropdown } from "@/components/ui/Dropdown";
import { ManagerInput } from "@/components/ui/filters";
import { cn } from "@/utils/cn";
import type { FilterValues, Schema } from "@/types/contracts";

const CUTS: {
  name: Exclude<keyof Schema<"ReportFilterOptionsData">, "manager_name">;
  label: string;
  all: string;
}[] = [
  { name: "leader", label: "Leader", all: "All leaders" },
  { name: "department", label: "Department", all: "All departments" },
  { name: "category", label: "Category", all: "All categories" },
  { name: "business_unit", label: "BU", all: "All BUs" },
  { name: "level", label: "Level", all: "All levels" },
  { name: "office_location", label: "Office", all: "All offices" },
];
export const CUT_NAMES = [
  "manager_name",
  ...CUTS.map((cut) => cut.name),
] as const;

export function FilterBar({
  draft,
  options,
  period,
  onField,
  onClear,
}: {
  draft: FilterValues;
  options?: Schema<"ReportFilterOptionsData">;
  period: ReactNode;
  onField: (name: string, value: string) => void;
  onClear: () => void;
}) {
  const [open, setOpen] = useState(false);
  const active = CUT_NAMES.filter((name) => draft[name]).length;
  return (
    <section className="panel filter-bar" aria-label="Period and filters">
      <div className="filter-period">{period}</div>
      <button
        type="button"
        className={cn("filter-toggle", open && "active")}
        aria-expanded={open}
        aria-controls="cut-filters"
        onClick={() => setOpen(!open)}
      >
        <SlidersHorizontal size={15} /> Filters
        {active > 0 && <span className="count-badge">{active}</span>}
      </button>
      <div id="cut-filters" className={cn("filter-cuts", open && "open")}>
        <label>
          Manager
          <ManagerInput
            compact
            value={draft.manager_name ?? ""}
            scope={draft}
            onChange={(value) => onField("manager_name", value)}
          />
        </label>
        {CUTS.map((cut) => (
          <label key={cut.name}>
            {cut.label}
            <Dropdown
              ariaLabel={cut.label}
              value={draft[cut.name] ?? ""}
              onChange={(value) => onField(cut.name, value)}
              options={[
                { value: "", label: cut.all },
                ...(options?.[cut.name] ?? []).map((value) => ({
                  value,
                  label: value,
                })),
              ]}
            />
          </label>
        ))}
        {active > 0 && (
          <button type="button" className="filter-clear" onClick={onClear}>
            <X size={14} /> Clear
          </button>
        )}
      </div>
    </section>
  );
}
