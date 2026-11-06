import { useLayoutEffect, useRef, useState } from "react";

export interface TrendPoint {
  id: string;
  label: string;
  expected: number;
  present: number;
  compliance: number | null;
}

const MIN_HEIGHT = 120;
const MARGIN = { top: 12, right: 42, bottom: 24, left: 34 };
const TICKS = [0, 50, 100];

export function TrendChart({
  points,
  title,
}: {
  points: TrendPoint[];
  title: string;
}) {
  const frame = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ width: 0, height: 0 });
  const [active, setActive] = useState<number | null>(null);

  useLayoutEffect(() => {
    const element = frame.current;
    if (!element) return;
    const measure = ({ width, height }: { width: number; height: number }) =>
      setSize({ width, height });
    const observer = new ResizeObserver(([entry]) =>
      measure(entry.contentRect),
    );
    observer.observe(element);
    measure(element.getBoundingClientRect());
    return () => observer.disconnect();
  }, []);

  // The chart grows to fill its card, so the side column ends with the table.
  const { width } = size;
  const height = Math.max(MIN_HEIGHT, Math.round(size.height));
  const plotWidth = Math.max(0, width - MARGIN.left - MARGIN.right);
  const plotHeight = height - MARGIN.top - MARGIN.bottom;
  const step = points.length > 1 ? plotWidth / (points.length - 1) : 0;
  const x = (index: number) =>
    MARGIN.left + (points.length > 1 ? index * step : plotWidth / 2);
  const y = (value: number) =>
    MARGIN.top +
    plotHeight -
    (Math.min(100, Math.max(0, value)) / 100) * plotHeight;

  // A month or week with nobody expected breaks the line instead of reading as 0%.
  const lines: { index: number; value: number }[][] = [];
  points.forEach((point, index) => {
    if (point.compliance === null) {
      if (lines.at(-1)?.length) lines.push([]);
      return;
    }
    if (!lines.length) lines.push([]);
    lines.at(-1)!.push({ index, value: point.compliance });
  });
  const drawn = lines.filter((line) => line.length);
  const path = (line: { index: number; value: number }[]) =>
    line
      .map(
        (point, order) =>
          `${order ? "L" : "M"}${x(point.index)},${y(point.value)}`,
      )
      .join(" ");
  const lastIndex = drawn.length ? drawn.at(-1)!.at(-1)!.index : -1;
  const nearest = (clientX: number) => {
    const rect = frame.current?.getBoundingClientRect();
    if (!rect || !points.length) return null;
    if (points.length === 1) return 0;
    return Math.max(
      0,
      Math.min(
        points.length - 1,
        Math.round((clientX - rect.left - MARGIN.left) / step),
      ),
    );
  };
  const current = active === null ? null : points[active];
  const anchor =
    current?.compliance == null ? MARGIN.top + 30 : y(current.compliance);
  const below = anchor < 72;
  const tooltipLeft =
    active === null
      ? 0
      : Math.min(Math.max(x(active), 76), Math.max(76, width - 76));

  return (
    <div className="trend-chart small" ref={frame}>
      {width > 0 && (
        <svg
          width={width}
          height={height}
          role="img"
          tabIndex={0}
          aria-label={`${title}. Use the arrow keys to read each point.`}
          onPointerMove={(event) => setActive(nearest(event.clientX))}
          onPointerLeave={() => setActive(null)}
          onBlur={() => setActive(null)}
          onKeyDown={(event) => {
            if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
            event.preventDefault();
            const delta = event.key === "ArrowRight" ? 1 : -1;
            setActive((previous) =>
              Math.max(
                0,
                Math.min(
                  points.length - 1,
                  (previous ?? (delta > 0 ? -1 : points.length)) + delta,
                ),
              ),
            );
          }}
        >
          {TICKS.map((tick) => (
            <g key={tick}>
              <line
                className="trend-grid"
                x1={MARGIN.left}
                x2={width - MARGIN.right}
                y1={y(tick)}
                y2={y(tick)}
              />
              <text
                className="trend-axis"
                x={MARGIN.left - 6}
                y={y(tick)}
                textAnchor="end"
                dominantBaseline="middle"
              >
                {tick}%
              </text>
            </g>
          ))}
          {points.map((point, index) =>
            index === 0 || index === points.length - 1 ? (
              <text
                key={point.id}
                className="trend-axis"
                x={x(index)}
                y={height - 6}
                textAnchor={
                  points.length === 1 ? "middle" : index === 0 ? "start" : "end"
                }
              >
                {point.label}
              </text>
            ) : null,
          )}
          {drawn.map((line) => (
            <path key={line[0].index} className="trend-line" d={path(line)} />
          ))}
          {active !== null && (
            <line
              className="trend-crosshair"
              x1={x(active)}
              x2={x(active)}
              y1={MARGIN.top}
              y2={y(0)}
            />
          )}
          {points.map((point, index) =>
            point.compliance === null ? null : (
              <circle
                key={point.id}
                className="trend-dot"
                cx={x(index)}
                cy={y(point.compliance)}
                r={active === index ? 5 : 4}
              />
            ),
          )}
          {lastIndex >= 0 && (
            <text
              className="trend-end-label"
              x={x(lastIndex) + 8}
              y={y(points[lastIndex].compliance!)}
              dominantBaseline="middle"
            >
              {points[lastIndex].compliance!.toFixed(0)}%
            </text>
          )}
        </svg>
      )}
      {current && (
        <div
          className={`trend-tooltip ${below ? "below" : "above"}`}
          style={{ left: tooltipLeft, top: below ? anchor + 12 : anchor - 12 }}
        >
          <strong>
            {current.compliance === null
              ? "No office days"
              : `${current.compliance.toFixed(1)}%`}
          </strong>
          <span>{current.label}</span>
          <span>
            {current.present} of {current.expected} days present
          </span>
        </div>
      )}
      <div className="sr-only">
        <table>
          <caption>{title}</caption>
          <thead>
            <tr>
              <th scope="col">Period</th>
              <th scope="col">Present days</th>
              <th scope="col">Expected days</th>
              <th scope="col">Compliance</th>
            </tr>
          </thead>
          <tbody>
            {points.map((point) => (
              <tr key={point.id}>
                <td>{point.label}</td>
                <td>{point.present}</td>
                <td>{point.expected}</td>
                <td>
                  {point.compliance === null ? "—" : `${point.compliance}%`}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
