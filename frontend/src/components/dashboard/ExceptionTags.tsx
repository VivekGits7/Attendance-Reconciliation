import { cn } from "@/utils/cn";
import type { Schema } from "@/types/contracts";

export type ExceptionType = Schema<"ExceptionType">;

export const EXCEPTIONS: {
  value: ExceptionType;
  label: string;
  short: string;
  means: string;
}[] = [
  {
    value: "rostered_absent",
    label: "Rostered but absent",
    short: "Absent",
    means: "Was rostered to come to office on a day but never swiped in.",
  },
  {
    value: "low_compliance",
    label: "Low compliance",
    short: "Low",
    means:
      "Came in on too few of their rostered office days, below the target (80% by default).",
  },
  {
    value: "repeat",
    label: "Repeat non-compliance",
    short: "Repeat",
    means:
      "Missed office days in 3 or more different weeks, or was also flagged last month.",
  },
  {
    value: "unrostered_presence",
    label: "Unrostered presence",
    short: "Unrostered",
    means:
      "Swiped into office on a day they were not rostered for. Extra office days.",
  },
  {
    value: "roster_gap",
    label: "Roster gap",
    short: "Roster gap",
    means:
      "Roster and swipes do not match up. Rostered but no swipes at all, or swiping in but missing from the roster.",
  },
  {
    value: "remark_review",
    label: "Remark needs review",
    short: "Remark",
    means:
      "Their roster remark, like leave or travel, needs HR to check it before it counts.",
  },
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
