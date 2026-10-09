import { Check, Minus, Star, X } from "lucide-react";
import { cn } from "@/utils/cn";
import type { Schema } from "@/types/contracts";

type Day = Schema<"EmployeeDaysData">["days"][number];
type Status = Day["status"];

const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const STATUS: Record<Status, { label: string; short: string }> = {
  present: { label: "Present", short: "Present" },
  absent: { label: "Absent", short: "Absent" },
  holiday: { label: "Holiday", short: "Holiday" },
  not_scheduled: { label: "Not scheduled", short: "Off" },
  weekend: { label: "Weekend", short: "Weekend" },
  not_on_roster: { label: "Not on roster", short: "No roster" },
};
const LEGEND_ORDER: Status[] = [
  "present",
  "absent",
  "holiday",
  "not_scheduled",
  "weekend",
  "not_on_roster",
];

const parse = (value: string) => new Date(`${value}T00:00:00`);
const clock = (value: string | null) =>
  value
    ? new Date(value).toLocaleTimeString("en-IN", {
        hour: "2-digit",
        minute: "2-digit",
      })
    : null;

function StatusIcon({ status }: { status: Status }) {
  if (status === "present") return <Check size={12} strokeWidth={2.5} />;
  if (status === "absent") return <X size={12} strokeWidth={2.5} />;
  if (status === "holiday") return <Star size={11} strokeWidth={2.2} />;
  return <Minus size={12} />;
}

export function DayCalendar({ days }: { days: Day[] }) {
  const months = new Map<string, Day[]>();
  for (const day of days) {
    const key = day.date.slice(0, 7);
    months.set(key, [...(months.get(key) ?? []), day]);
  }
  const counts = days.reduce<Partial<Record<Status, number>>>((total, day) => {
    total[day.status] = (total[day.status] ?? 0) + 1;
    return total;
  }, {});

  return (
    <div className="day-calendar">
      <ul className="day-legend" aria-label="Days in this period">
        {LEGEND_ORDER.filter((status) => counts[status]).map((status) => (
          <li
            key={status}
            className={cn("day-legend-item", `status-${status}`)}
          >
            <span className="day-legend-swatch">
              <StatusIcon status={status} />
            </span>
            {STATUS[status].label}
            <strong>{counts[status]}</strong>
          </li>
        ))}
      </ul>
      {[...months.entries()].map(([key, monthDays]) => {
        const first = parse(monthDays[0].date);
        const offset = (first.getDay() + 6) % 7;
        return (
          <section
            key={key}
            className="day-month"
            aria-label={first.toLocaleDateString("en-IN", {
              month: "long",
              year: "numeric",
            })}
          >
            <h4>
              {first.toLocaleDateString("en-IN", {
                month: "long",
                year: "numeric",
              })}
            </h4>
            <div className="day-grid" aria-hidden>
              {WEEKDAYS.map((weekday) => (
                <span key={weekday} className="day-weekday">
                  {weekday}
                </span>
              ))}
            </div>
            <ol className="day-grid">
              {Array.from({ length: offset }, (_, index) => (
                <li key={`blank-${index}`} className="day-blank" aria-hidden />
              ))}
              {monthDays.map((day) => {
                const date = parse(day.date);
                const firstPunch = clock(day.first_punch);
                const lastPunch = clock(day.last_punch);
                const spoken = [
                  date.toLocaleDateString("en-IN", {
                    weekday: "long",
                    day: "numeric",
                    month: "long",
                  }),
                  STATUS[day.status].label,
                  day.holiday,
                  firstPunch && `in ${firstPunch}`,
                  lastPunch && `out ${lastPunch}`,
                ]
                  .filter(Boolean)
                  .join(", ");
                return (
                  <li
                    key={day.date}
                    className={cn("day-tile", `status-${day.status}`)}
                    aria-label={spoken}
                    title={spoken}
                  >
                    <div className="day-tile-top">
                      <span className="day-number">{date.getDate()}</span>
                      <span className="day-icon">
                        <StatusIcon status={day.status} />
                      </span>
                    </div>
                    <span className="day-status">
                      {day.holiday ?? STATUS[day.status].short}
                    </span>
                    {(firstPunch || lastPunch) && (
                      <span className="day-times">
                        {firstPunch && <span>In {firstPunch}</span>}
                        {lastPunch && lastPunch !== firstPunch && (
                          <span>Out {lastPunch}</span>
                        )}
                      </span>
                    )}
                  </li>
                );
              })}
            </ol>
          </section>
        );
      })}
    </div>
  );
}
