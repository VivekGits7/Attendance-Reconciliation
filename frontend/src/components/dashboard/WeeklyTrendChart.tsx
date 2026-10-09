import { useLayoutEffect, useRef, useState } from "react";
import { percent } from "@/utils/format";
import type { Schema } from "@/types/contracts";

type Week = Schema<"TrendPointData">;

const HEIGHT = 220;
const MARGIN = { top: 16, right: 52, bottom: 30, left: 44 };
const TICKS = [0, 25, 50, 75, 100];

const parse = (value: string) => {
  const [year, month, day] = value.split("-").map(Number);
  return new Date(year, month - 1, day);
};
const short = (value: string) =>
  parse(value).toLocaleDateString("en-IN", { day: "numeric", month: "short" });
export const weekLabel = (week: Week) => {
  const start = parse(week.week_start);
  const end = parse(week.week_end);
  return start.getMonth() === end.getMonth()
    ? `${start.getDate()}–${short(week.week_end)}`
    : `${short(week.week_start)} – ${short(week.week_end)}`;
};

export function WeeklyTrendChart({ weeks }: { weeks: Week[] }) {
  const frame = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  const [active, setActive] = useState<number | null>(null);

  useLayoutEffect(() => {
    const element = frame.current;
    if (!element) return;
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width));
    observer.observe(element);
    setWidth(element.getBoundingClientRect().width);
    return () => observer.disconnect();
  }, []);

  const plotWidth = Math.max(0, width - MARGIN.left - MARGIN.right);
  const plotHeight = HEIGHT - MARGIN.top - MARGIN.bottom;
  const step = weeks.length > 1 ? plotWidth / (weeks.length - 1) : 0;
  const x = (index: number) => MARGIN.left + (weeks.length > 1 ? index * step : plotWidth / 2);
  const y = (value: number) => MARGIN.top + plotHeight - (Math.min(100, Math.max(0, value)) / 100) * plotHeight;
  const labelEvery = Math.max(1, Math.ceil(weeks.length / Math.max(1, Math.floor(plotWidth / 76))));

  const segments: { index: number; value: number }[][] = [];
  weeks.forEach((week, index) => {
    if (week.compliance === null) {
      if (segments.at(-1)?.length) segments.push([]);
      return;
    }
    if (!segments.length) segments.push([]);
    segments.at(-1)!.push({ index, value: week.compliance });
  });
  const lines = segments.filter((segment) => segment.length);
  const linePath = (segment: { index: number; value: number }[]) =>
    segment.map((point, order) => `${order ? "L" : "M"}${x(point.index)},${y(point.value)}`).join(" ");
  const areaPath = (segment: { index: number; value: number }[]) =>
    `${linePath(segment)} L${x(segment.at(-1)!.index)},${y(0)} L${x(segment[0].index)},${y(0)} Z`;
  const lastIndex = lines.length ? lines.at(-1)!.at(-1)!.index : -1;

  const nearest = (clientX: number) => {
    const rect = frame.current?.getBoundingClientRect();
    if (!rect || !weeks.length) return null;
    if (weeks.length === 1) return 0;
    return Math.max(0, Math.min(weeks.length - 1, Math.round((clientX - rect.left - MARGIN.left) / step)));
  };
  const current = active === null ? null : weeks[active];
  const tooltipLeft = active === null ? 0 : Math.min(Math.max(x(active), 80), Math.max(80, width - 80));
  const anchor = current?.compliance == null ? MARGIN.top + 40 : y(current.compliance);
  const tooltipBelow = anchor < 90;

  return (
    <div className="trend-chart" ref={frame}>
      {width > 0 && (
        <svg
          width={width}
          height={HEIGHT}
          role="img"
          tabIndex={0}
          aria-label={`Weekly compliance from ${weeks[0] ? weekLabel(weeks[0]) : ""} to ${weeks.at(-1) ? weekLabel(weeks.at(-1)!) : ""}. Use the arrow keys to read each week.`}
          onPointerMove={(event) => setActive(nearest(event.clientX))}
          onPointerLeave={() => setActive(null)}
          onBlur={() => setActive(null)}
          onKeyDown={(event) => {
            if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
            event.preventDefault();
            const delta = event.key === "ArrowRight" ? 1 : -1;
            setActive((previous) => Math.max(0, Math.min(weeks.length - 1, (previous ?? (delta > 0 ? -1 : weeks.length)) + delta)));
          }}
        >
          {TICKS.map((tick) => (
            <g key={tick}>
              <line className="trend-grid" x1={MARGIN.left} x2={width - MARGIN.right} y1={y(tick)} y2={y(tick)} />
              <text className="trend-axis" x={MARGIN.left - 8} y={y(tick)} textAnchor="end" dominantBaseline="middle">
                {tick}%
              </text>
            </g>
          ))}
          {weeks.map((week, index) =>
            index === weeks.length - 1 ||
            (index % labelEvery === 0 && weeks.length - 1 - index >= labelEvery) ? (
              <text
                key={week.week_start}
                className="trend-axis"
                x={x(index)}
                y={HEIGHT - 8}
                textAnchor={weeks.length === 1 ? "middle" : index === 0 ? "start" : index === weeks.length - 1 ? "end" : "middle"}
              >
                {weekLabel(week)}
              </text>
            ) : null,
          )}
          {lines.map((segment) => (
            <path key={`area-${segment[0].index}`} className="trend-area" d={areaPath(segment)} />
          ))}
          {lines.map((segment) => (
            <path key={`line-${segment[0].index}`} className="trend-line" d={linePath(segment)} />
          ))}
          {active !== null && (
            <line className="trend-crosshair" x1={x(active)} x2={x(active)} y1={MARGIN.top} y2={y(0)} />
          )}
          {weeks.map((week, index) =>
            week.compliance === null ? null : (
              <circle
                key={week.week_start}
                className="trend-dot"
                cx={x(index)}
                cy={y(week.compliance)}
                r={active === index ? 5.5 : 4}
              />
            ),
          )}
          {lastIndex >= 0 && (
            <text
              className="trend-end-label"
              x={x(lastIndex) + 10}
              y={y(weeks[lastIndex].compliance!)}
              dominantBaseline="middle"
            >
              {percent(weeks[lastIndex].compliance)}
            </text>
          )}
        </svg>
      )}
      {current && (
        <div
          className={`trend-tooltip ${tooltipBelow ? "below" : "above"}`}
          style={{ left: tooltipLeft, top: tooltipBelow ? anchor + 14 : anchor - 14 }}
        >
          <strong>{current.compliance === null ? "No office days" : percent(current.compliance)}</strong>
          <span>{weekLabel(current)}</span>
          <span>
            {current.present_days} of {current.expected_days} office days present
          </span>
        </div>
      )}
      <table className="sr-only">
        <caption>Weekly attendance compliance</caption>
        <thead>
          <tr>
            <th scope="col">Week</th>
            <th scope="col">Present days</th>
            <th scope="col">Expected days</th>
            <th scope="col">Compliance</th>
          </tr>
        </thead>
        <tbody>
          {weeks.map((week) => (
            <tr key={week.week_start}>
              <td>{weekLabel(week)}</td>
              <td>{week.present_days}</td>
              <td>{week.expected_days}</td>
              <td>{percent(week.compliance)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
