import { Component, type ReactNode } from "react";
import { Button } from "@/components/ui/button";

export class ErrorBoundary extends Component<
  { children: ReactNode },
  { failed: boolean }
> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    if (this.state.failed)
      return (
        <div role="alert" className="mx-auto my-16 max-w-md space-y-4 px-6">
          <h1 className="text-xl font-semibold">The workspace couldn’t load</h1>
          <p className="text-sm text-muted-foreground">
            Reload the page to try again. Your saved attendance data is safe.
          </p>
          <Button onClick={() => window.location.reload()}>
            Reload workspace
          </Button>
        </div>
      );
    return this.props.children;
  }
}
