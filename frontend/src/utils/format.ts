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
export function lastMonth() {
  const today = new Date();
  const date = (value: Date) =>
    `${value.getFullYear()}-${String(value.getMonth() + 1).padStart(2, "0")}-${String(value.getDate()).padStart(2, "0")}`;
  return {
    date_from: date(new Date(today.getFullYear(), today.getMonth() - 1, 1)),
    date_to: date(new Date(today.getFullYear(), today.getMonth(), 0)),
  };
}
