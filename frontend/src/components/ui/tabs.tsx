import type { ReactNode } from "react";
import * as Tabs from "@radix-ui/react-tabs";
import { InfoTip } from "@/components/ui/InfoTip";
import { cn } from "@/utils/cn";

export function TabView({
  tabs,
  value,
  onChange,
}: {
  tabs: {
    value: string;
    label: string;
    content: ReactNode;
    info?: { means: string; use: string };
  }[];
  value?: string;
  onChange?: (value: string) => void;
}) {
  return (
    <Tabs.Root
      defaultValue={tabs[0]?.value}
      value={
        value === undefined
          ? undefined
          : tabs.some((tab) => tab.value === value)
            ? value
            : tabs[0]?.value
      }
      onValueChange={onChange}
    >
      <Tabs.List
        aria-label="Workspace sections"
        className="mb-3 flex max-w-full gap-1 overflow-x-auto border-b border-border"
      >
        {tabs.map((tab) => (
          <span
            key={tab.value}
            className={cn("flex shrink-0 items-center", tab.info && "pr-2")}
          >
            <Tabs.Trigger
              value={tab.value}
              className={cn(
                "min-h-9 shrink-0 border-b-2 border-transparent px-3 text-xs font-medium text-muted-foreground outline-none hover:text-foreground focus-visible:bg-muted data-[state=active]:border-primary data-[state=active]:text-primary max-md:min-h-11",
                // The info icon sits right after the label, so the label drops its right padding.
                tab.info && "pr-0.5",
              )}
            >
              {tab.label}
            </Tabs.Trigger>
            {tab.info && (
              <InfoTip
                label={tab.label}
                means={tab.info.means}
                use={tab.info.use}
              />
            )}
          </span>
        ))}
      </Tabs.List>
      {tabs.map((tab) => (
        <Tabs.Content
          key={tab.value}
          value={tab.value}
          className="focus-visible:outline-2 focus-visible:outline-primary"
        >
          {tab.content}
        </Tabs.Content>
      ))}
    </Tabs.Root>
  );
}
