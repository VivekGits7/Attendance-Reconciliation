import type { ReactNode } from "react";
import * as Tabs from "@radix-ui/react-tabs";

export function TabView({
  tabs,
  value,
  onChange,
}: {
  tabs: { value: string; label: string; content: ReactNode }[];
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
        className="mb-6 flex max-w-full gap-1 overflow-x-auto border-b border-border"
      >
        {tabs.map((tab) => (
          <Tabs.Trigger
            key={tab.value}
            value={tab.value}
            className="min-h-11 shrink-0 border-b-2 border-transparent px-4 text-sm font-medium text-muted-foreground focus-visible:outline-2 focus-visible:outline-primary data-[state=active]:border-primary data-[state=active]:text-primary"
          >
            {tab.label}
          </Tabs.Trigger>
        ))}
      </Tabs.List>
      {tabs.map((tab) => (
        <Tabs.Content
          key={tab.value}
          value={tab.value}
          className="space-y-6 focus-visible:outline-2 focus-visible:outline-primary"
        >
          {tab.content}
        </Tabs.Content>
      ))}
    </Tabs.Root>
  );
}
