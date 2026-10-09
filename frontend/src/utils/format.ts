export function label(value: string) {
  return value
    .replaceAll("_", " ")
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}
export function percent(value: number | null | undefined) {
  return value == null ? "Not scheduled" : `${value.toFixed(1)}%`;
}
export function display(value: unknown): string {
  if (value == null || value === "") return "—";
  if (typeof value === "boolean") return value ? "Yes" : "No";

  if (Array.isArray(value)) return value.map(display).join(", ") || "—";

  if (typeof value === "object")
    return Object.entries(value)
      .map(([key, item]) => `${label(key)}: ${display(item)}`)
      .join(" · ");

  if (typeof value === "string" && /^\d{4}-\d\d-\d\dT/.test(value))
    return new Date(value).toLocaleString();
  return String(value);
}
export function lastWeek() {
  const today = new Date();
  const monday = new Date(
    today.getFullYear(),
    today.getMonth(),
    today.getDate() - ((today.getDay() + 6) % 7),
  );
  const from = new Date(monday);
  from.setDate(from.getDate() - 7);
  const to = new Date(monday);
  to.setDate(to.getDate() - 1);
  const date = (value: Date) =>
    `${value.getFullYear()}-${String(value.getMonth() + 1).padStart(2, "0")}-${String(value.getDate()).padStart(2, "0")}`;
  return { date_from: date(from), date_to: date(to) };
}
