export type ImportKind = "roster" | "punches";

export const IMPORT_SOURCES: Record<
  ImportKind,
  { title: string; description: string }
> = {
  roster: {
    title: "Employee roster",
    description: "Employees, their managers and weekly office days.",
  },
  punches: {
    title: "Access-card records",
    description: "Daily punch export from the card system.",
  },
};
