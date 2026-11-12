import { TrendingDown, TrendingUp } from "lucide-react";
import { InfoTip } from "@/components/ui/InfoTip";
import { cn } from "@/utils/cn";
import type { Schema } from "@/types/contracts";

export function KpiStrip({
  summary,
  change,
  loading,
}: {
  summary?: Schema<"ReportSummaryData">;
  change?: number | null;
  loading: boolean;
}) {
  const count = (value?: number) => value?.toLocaleString() ?? "—";
  const items = [
    {
      label: "Employees rostered",
      value: count(summary?.employees),
      means:
        "People on the roster for these dates and filters, including anyone with no office days.",
      use: "Check it matches HR's headcount before trusting the rest.",
    },
    {
      label: "Rostered days",
      value: count(summary?.expected_days),
      means:
        "Office days people were expected in. Holidays and days excused by a remark are left out.",
      use: "If it looks too high, add the missing holidays or remarks.",
    },
    {
      label: "Present days",
      value: count(summary?.present_days),
      means: "Rostered days with at least one card swipe.",
      use: "Present days plus absent days always equals rostered days.",
    },
    {
      label: "Absent days",
      value: count(summary?.absent_days),
      means: "Rostered days with no card swipe at all.",
      use: "Sort the table by Absent to see who these days belong to.",
    },
    {
      label: "Excused days",
      value: count(summary?.excused_days),
      means:
        "Days excused by a remark, such as leave. They are left out of rostered days.",
      use: "If it looks too high, check the remarks in HR review.",
    },
    {
      label: "Extra days",
      value: count(summary?.extra_days),
      means:
        "Weekdays people swiped in even though they were not rostered that day.",
      use: "A high number can mean the roster is out of date.",
    },
    {
      label: "Compliance",
      value:
        summary?.compliance == null ? "—" : `${summary.compliance.toFixed(1)}%`,
      change,
      means:
        "Present days divided by rostered days. Anyone under 80% gets the Low tag.",
      use: "The headline number. Pick a manager or leader above to compare teams.",
    },
    {
      label: "Exceptions",
      value: count(summary?.exceptions),
      means:
        "Total tags on rostered people. One person can have several, like Absent and Low.",
      use: "See the Exceptions panel for the split and select one to filter the table.",
    },
    {
      label: "Open items",
      value: count(summary?.open_items),
      means:
        "People tagged Absent, Low or Repeat with no manager action recorded yet.",
      use: "Your to-do list. Send manager packs, then upload them back to close items.",
    },
  ];
  return (
    <dl className="kpi-strip" aria-busy={loading}>
      {items.map((item) => (
        <div className="kpi" key={item.label}>
          <dt>
            {item.label}
            <InfoTip label={item.label} means={item.means} use={item.use} />
          </dt>
          <dd className={cn(loading && "kpi-loading")}>
            {item.value}
            {item.change != null && (
              <span className="kpi-change">
                {item.change >= 0 ? (
                  <TrendingUp size={13} className="text-[var(--green)]" />
                ) : (
                  <TrendingDown size={13} className="text-[var(--amber)]" />
                )}
                {item.change > 0 ? "+" : ""}
                {item.change.toFixed(1)} pts vs last month
              </span>
            )}
          </dd>
        </div>
      ))}
    </dl>
  );
}
