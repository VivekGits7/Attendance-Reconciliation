import { cn } from "@/utils/cn";
import type { Schema } from "@/types/contracts";

type Weekday = Schema<"Weekday">;

const WEEK: { day: Weekday; short: string; name: string }[] = [
  { day: "monday", short: "M", name: "Monday" },
  { day: "tuesday", short: "T", name: "Tuesday" },
  { day: "wednesday", short: "W", name: "Wednesday" },
  { day: "thursday", short: "T", name: "Thursday" },
  { day: "friday", short: "F", name: "Friday" },
];

export function WeekStrip({ days }: { days: Weekday[] }) {
  const office = new Set(days);
  const names = WEEK.filter(({ day }) => office.has(day)).map(
    ({ name }) => name,
  );
  return (
    <span
      className="week-strip"
      role="img"
      aria-label={
        names.length ? `Office days: ${names.join(", ")}` : "No office days"
      }
    >
      {WEEK.map(({ day, short, name }) => (
        <span
          key={day}
          title={`${name}: ${office.has(day) ? "office day" : "not scheduled"}`}
          className={cn("week-strip-day", office.has(day) && "on")}
        >
          {short}
        </span>
      ))}
    </span>
  );
}
