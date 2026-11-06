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
  excused: { label: "Excused", short: "Excused" },
  unrostered_present: { label: "Present, not rostered", short: "Extra" },
};

const parse = (value: string) => new Date(`${value}T00:00:00`);
const clock = (value: string | null) =>
  value
    ? new Date(value).toLocaleTimeString("en-IN", {
        hour: "2-digit",
        minute: "2-digit",
      })
    : null;

export function DayCalendar({ days }: { days: Day[] }) {
  const months = new Map<string, Day[]>();
  for (const day of days) {
    const key = day.date.slice(0, 7);
    months.set(key, [...(months.get(key) ?? []), day]);
  }

  return (
    <div className="day-calendar">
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
                  day.excuse?.remark,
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
                    <span className="day-number">{date.getDate()}</span>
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
