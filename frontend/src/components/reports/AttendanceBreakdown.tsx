import { useState } from "react";
import { CATEGORY_LABELS } from "@/components/remarks/remarkLabels";
import { cn } from "@/utils/cn";
import type { Schema } from "@/types/contracts";

type Day = Schema<"EmployeeDaysData">["days"][number];

const WORK_WEEK = [
  ["monday", "Mon"],
  ["tuesday", "Tue"],
  ["wednesday", "Wed"],
  ["thursday", "Thu"],
  ["friday", "Fri"],
] as const;
const CALENDAR_WEEK = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

const parse = (value: string) => new Date(`${value}T00:00:00`);
const dayMonth = (value: string) =>
  parse(value).toLocaleDateString("en-IN", { day: "numeric", month: "short" });
const monthName = (value: string) =>
  parse(value).toLocaleDateString("en-IN", { month: "long", year: "numeric" });
const clock = (value: string | null) =>
  value
    ? new Date(value).toLocaleTimeString("en-IN", {
        hour: "2-digit",
        minute: "2-digit",
        hour12: false,
      })
    : null;

function groupDays(
  days: Day[],
  startsGroup: (day: Day, previous: Day) => boolean,
) {
  const groups: Day[][] = [];
  days.forEach((day, index) => {
    if (!index || startsGroup(day, days[index - 1])) groups.push([]);
    groups[groups.length - 1].push(day);
  });
  return groups;
}

// Present over rostered, the same rule the backend uses for compliance.
function tally(days: Day[]) {
  const present = days.filter((day) => day.status === "present").length;
  const rostered =
    present + days.filter((day) => day.status === "absent").length;
  return {
    present,
    rostered,
    compliance: rostered ? (present * 100) / rostered : null,
  };
}

function weekRange(week: Day[]) {
  const from = week[0].date;
  const to = week[week.length - 1].date;
  if (from === to) return dayMonth(to);
  const start =
    from.slice(0, 7) === to.slice(0, 7)
      ? String(Number(from.slice(8)))
      : dayMonth(from);
  return `${start}–${dayMonth(to)}`;
}

// Same number and bar as the compliance column in the main table.
function Compliance({ value }: { value: number | null }) {
  if (value === null)
    return (
      <span className="muted-value">
        <span aria-hidden>—</span>
        <span className="sr-only">No rostered days</span>
      </span>
    );
  return (
    <span className="compliance-cell">
      <span className="compliance-number">{value.toFixed(1)}%</span>
      <span className="compliance-track" aria-hidden>
        <span style={{ width: `${value}%` }} />
      </span>
    </span>
  );
}

// Each day that means something gets a tinted box; off days stay plain text.
function describe(
  day: Day,
): [label: string, tone: string | null, detail?: string] {
  switch (day.status) {
    case "present":
      return ["Present", "day-present"];
    case "absent":
      return ["Absent", "day-absent"];
    case "unrostered_present":
      return ["Unrostered", "day-unrostered"];
    case "excused":
      return day.excuse
        ? [
            CATEGORY_LABELS[day.excuse.category],
            "day-excused",
            day.excuse.remark,
          ]
        : ["Excused", "day-excused"];
    case "holiday":
      return ["Holiday", "day-off", day.holiday ?? undefined];
    case "weekend":
      return ["", "day-off"];
    case "not_on_roster":
      return ["No roster", null];
    default:
      return ["Not rostered", null];
  }
}

const cellClass = (day?: Day | null) => {
  const tone = day && describe(day)[1];
  return cn(tone && ["toned", tone]);
};

function DayMark({ day }: { day: Day }) {
  const [label, tone, detail] = describe(day);
  const first = clock(day.first_punch);
  const last = clock(day.last_punch);
  const time = first && last && last !== first ? `${first}–${last}` : first;
  // Second line: punch times on worked days, otherwise the holiday name or remark.
  const note = time ?? detail;
  if (!label) return null;
  return (
    <span className={cn("day-mark", !tone && "quiet")} title={detail}>
      <span className="day-mark-label">{label}</span>
      {note && <span className="day-mark-note">{note}</span>}
    </span>
  );
}

function WeeklyView({ weeks }: { weeks: Day[][] }) {
  return (
    <table className="day-sheet">
      <thead>
        <tr>
          <th scope="col" className="week-col">
            Week
          </th>
          <th scope="col" className="rate-col">
            Compliance
          </th>
          {WORK_WEEK.map(([weekday, short]) => (
            <th key={weekday} scope="col">
              {short}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {weeks.map((week, index) => (
          <tr key={week[0].date}>
            <th scope="row">
              <span className="week-label">
                <strong>W{index + 1}</strong>
                {weekRange(week)}
              </span>
            </th>
            <td>
              <Compliance value={tally(week).compliance} />
            </td>
            {WORK_WEEK.map(([weekday]) => {
              const day = week.find((item) => item.weekday === weekday);
              return (
                <td key={weekday} className={cellClass(day)}>
                  {day && <DayMark day={day} />}
                </td>
              );
            })}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function CalendarView({ months }: { months: Day[][] }) {
  return months.map((month) => {
    const offset = (parse(month[0].date).getDay() + 6) % 7;
    const cells: (Day | null)[] = [...Array<null>(offset).fill(null), ...month];
    const rows = Array.from({ length: Math.ceil(cells.length / 7) }, (_, row) =>
      cells.slice(row * 7, row * 7 + 7),
    );
    return (
      <table key={month[0].date} className="day-sheet calendar">
        {months.length > 1 && <caption>{monthName(month[0].date)}</caption>}
        <thead>
          <tr>
            {CALENDAR_WEEK.map((weekday) => (
              <th key={weekday} scope="col">
                {weekday}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, index) => (
            <tr key={index}>
              {CALENDAR_WEEK.map((weekday, column) => {
                const day = row[column];
                return (
                  <td
                    key={weekday}
                    className={column > 4 ? "toned day-off" : cellClass(day)}
                  >
                    {day && (
                      <>
                        <span className="day-number">
                          {Number(day.date.slice(8))}
                        </span>
                        <DayMark day={day} />
                      </>
                    )}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    );
  });
}

export function AttendanceBreakdown({
  employee,
  days,
}: {
  employee: Schema<"ReportEmployeeItem">;
  days: Day[];
}) {
  const [view, setView] = useState<"weekly" | "calendar">("weekly");
  const months = groupDays(
    days,
    (day, previous) => day.date.slice(0, 7) !== previous.date.slice(0, 7),
  );
  const weeks = groupDays(days, (day) => day.weekday === "monday");
  const exceptions = [
    {
      label: "Absent",
      tone: "day-absent",
      count: employee.missed_days,
      unit: "day",
      means: "Rostered day, no swipe, no approved leave",
    },
    {
      label: "Unrostered",
      tone: "day-unrostered",
      count: employee.unrostered_dates.length,
      unit: "day",
      means: "Swipe on a day that is not on the roster",
    },
    {
      label: "Repeat",
      tone: "day-repeat",
      count: employee.exceptions.includes("repeat")
        ? weeks.filter((week) => week.some((day) => day.status === "absent"))
            .length
        : 0,
      unit: "week",
      means: "Absent in 3 or more weeks, or absent last month too",
    },
  ].filter((item) => item.count);
  return (
    <div className="attendance-breakdown">
      <ul className="month-list">
        {months.map((month) => {
          const { present, rostered, compliance } = tally(month);
          return (
            <li key={month[0].date}>
              <strong>{monthName(month[0].date)}</strong>
              <span className="month-days">
                {rostered
                  ? `${present} of ${rostered} rostered days present`
                  : "No rostered days"}
              </span>
              <Compliance value={compliance} />
            </li>
          );
        })}
      </ul>
      <ol className="week-boxes" aria-label="Compliance by week">
        {weeks.map((week, index) => {
          const { compliance } = tally(week);
          return (
            <li key={week[0].date} title={weekRange(week)}>
              <span>
                W{index + 1}
                <span className="sr-only">, {weekRange(week)}</span>
              </span>
              <strong>
                {compliance === null ? (
                  <>
                    <span aria-hidden>—</span>
                    <span className="sr-only">No rostered days</span>
                  </>
                ) : (
                  `${compliance.toFixed(1)}%`
                )}
              </strong>
            </li>
          );
        })}
      </ol>
      {employee.on_roster && (
        <div className="exceptions-box">
          <h4>Exceptions in this period</h4>
          {exceptions.length ? (
            <dl className="period-exceptions">
              {exceptions.map((item) => (
                <div key={item.label}>
                  <dt>
                    {/* Same box the matching days get in the grid, so it reads as a key. */}
                    <span className={cn("status-chip", item.tone)}>
                      {item.label}
                    </span>
                  </dt>
                  <dd className="period-count">
                    {item.count} {item.unit}
                    {item.count === 1 ? "" : "s"}
                  </dd>
                  <dd>{item.means}</dd>
                </div>
              ))}
            </dl>
          ) : (
            <p className="drawer-note">No absences or unrostered swipes.</p>
          )}
        </div>
      )}
      <div>
        <div className="days-heading">
          <h4>Day by day</h4>
          <div className="segmented" role="group" aria-label="Day view">
            {(["weekly", "calendar"] as const).map((option) => (
              <button
                key={option}
                type="button"
                aria-pressed={view === option}
                className={cn(view === option && "active")}
                onClick={() => setView(option)}
              >
                {option === "weekly" ? "Weekly" : "Calendar"}
              </button>
            ))}
          </div>
        </div>
        <div className="day-views">
          {view === "weekly" ? (
            <WeeklyView weeks={weeks} />
          ) : (
            <CalendarView months={months} />
          )}
        </div>
      </div>
    </div>
  );
}
