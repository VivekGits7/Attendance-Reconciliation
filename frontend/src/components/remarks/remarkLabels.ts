import type { Schema } from "@/types/contracts";

export const CATEGORY_LABELS: Record<Schema<"RemarkCategory">, string> = {
  leave: "Leave",
  remote: "Remote",
  onsite: "Onsite or client",
  notice_period: "Notice period",
  other: "Other exemption",
  flag_only: "Flag for HR",
  not_excused: "Not excused",
};

export const REVIEW_LABELS: Record<Schema<"RemarkReviewReason">, string> = {
  unrecognized: "No keyword matched",
  flag_only: "Partial or conditional remark",
  undated_leave: "Leave with no dates",
  unreadable_dates: "Dates could not be read",
};

export const DECISION_OPTIONS = (
  ["leave", "remote", "onsite", "notice_period", "other", "not_excused"] as const
).map((value) => ({ value, label: CATEGORY_LABELS[value] }));

export const KEYWORD_OPTIONS = (
  ["leave", "remote", "onsite", "notice_period", "other", "flag_only"] as const
).map((value) => ({ value, label: CATEGORY_LABELS[value] }));

export const rosterMonthOf = (day?: string) =>
  day ? `${day.slice(0, 7)}-01` : "";
