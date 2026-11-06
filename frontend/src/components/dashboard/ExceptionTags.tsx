import { cn } from "@/utils/cn";
import type { Schema } from "@/types/contracts";

export type ExceptionType = Schema<"ExceptionType">;

export const EXCEPTIONS: {
  value: ExceptionType;
  label: string;
  short: string;
}[] = [
  { value: "rostered_absent", label: "Rostered but absent", short: "Absent" },
  { value: "low_compliance", label: "Low compliance", short: "Low" },
  { value: "repeat", label: "Repeat non-compliance", short: "Repeat" },
  {
    value: "unrostered_presence",
    label: "Unrostered presence",
    short: "Unrostered",
  },
  { value: "roster_gap", label: "Roster gap", short: "Roster gap" },
  { value: "remark_review", label: "Remark needs review", short: "Remark" },
];

export function ExceptionTags({ tags }: { tags: ExceptionType[] }) {
  if (!tags.length) return <span className="exception-none">None</span>;
  return (
    <span className="exception-tags">
      {EXCEPTIONS.filter((item) => tags.includes(item.value)).map((item) => (
        <span
          key={item.value}
          title={item.label}
          className={cn("exception-tag", item.value)}
        >
          {item.short}
        </span>
      ))}
    </span>
  );
}
