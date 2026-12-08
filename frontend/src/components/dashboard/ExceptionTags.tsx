import type { Schema } from "@/types/contracts";

export type ExceptionType = Schema<"ExceptionType">;

export const EXCEPTIONS: {
  value: ExceptionType;
  label: string;
}[] = [
  { value: "rostered_absent", label: "Rostered but absent" },
  { value: "repeat", label: "Repeat non-compliance" },
  { value: "unrostered_presence", label: "Unrostered presence" },
];
