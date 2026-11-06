import type { ReactNode } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import { cn } from "@/utils/cn";

const MODAL_WIDTHS = { sm: "max-w-md", md: "max-w-xl", lg: "max-w-4xl" };

export function Modal({
  open,
  onOpenChange,
  title,
  description,
  size = "md",
  children,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description: string;
  size?: keyof typeof MODAL_WIDTHS;
  children: ReactNode;
}) {
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-slate-950/45" />
        <Dialog.Content
          onEscapeKeyDown={(event) => {
            if (document.querySelector("[data-popover]"))
              event.preventDefault();
          }}
          className={cn(
            "workspace-modal fixed inset-x-3 top-[5vh] z-50 mx-auto max-h-[90vh] overflow-y-auto rounded-[10px] border border-border bg-surface p-4 shadow-xl focus:outline-none",
            MODAL_WIDTHS[size],
          )}
        >
          <div className="mb-3 pr-10">
            <Dialog.Title className="text-sm font-semibold">
              {title}
            </Dialog.Title>
            <Dialog.Description className="mt-0.5 text-xs leading-5 text-muted-foreground">
              {description}
            </Dialog.Description>
          </div>
          <Dialog.Close
            className="absolute top-2.5 right-2.5 grid size-8 place-items-center rounded-md hover:bg-muted focus-visible:outline-2 focus-visible:outline-primary max-md:top-1.5 max-md:right-1.5 max-md:size-11"
            aria-label="Close dialog"
          >
            <X className="size-4" />
          </Dialog.Close>
          {children}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

export function Drawer({
  open,
  onOpenChange,
  title,
  description,
  children,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description: string;
  children: ReactNode;
}) {
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-slate-950/35" />
        <Dialog.Content
          onEscapeKeyDown={(event) => {
            if (document.querySelector("[data-popover]"))
              event.preventDefault();
          }}
          className="workspace-drawer focus:outline-none"
        >
          <div className="drawer-heading">
            <Dialog.Title className="text-base font-semibold">
              {title}
            </Dialog.Title>
            <Dialog.Description className="mt-1 text-xs text-muted-foreground">
              {description}
            </Dialog.Description>
            <Dialog.Close
              className="absolute top-2 right-2 grid size-11 place-items-center rounded-lg hover:bg-muted focus-visible:outline-2 focus-visible:outline-primary"
              aria-label="Close panel"
            >
              <X className="size-5" />
            </Dialog.Close>
          </div>
          <div className="drawer-body">{children}</div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
