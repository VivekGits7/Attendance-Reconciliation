import { Component, type ErrorInfo, type ReactNode } from "react";
import { RefreshCw, TriangleAlert } from "lucide-react";
import { Button } from "@/components/ui/button";

export class ErrorBoundary extends Component<
  { children: ReactNode },
  { error: Error | null }
> {
  state: { error: Error | null } = { error: null };
  static getDerivedStateFromError(error: Error) {
    return { error };
  }
  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("Workspace render failed", error, info.componentStack);
  }
  render() {
    const { error } = this.state;
    if (!error) return this.props.children;
    return (
      <main className="crash-page">
        <section role="alert" className="crash-card">
          <span className="crash-icon">
            <TriangleAlert size={22} />
          </span>
          <span className="eyebrow">SOMETHING WENT WRONG</span>
          <h1>The workspace couldn’t load</h1>
          <p>
            Reload the page to try again. Your saved attendance data is safe.
          </p>
          <Button
            className="crash-button"
            onClick={() => window.location.reload()}
          >
            <RefreshCw size={16} /> Reload workspace
          </Button>
          {error.message && (
            <details className="crash-details">
              <summary>Technical details</summary>
              <code>{error.message}</code>
            </details>
          )}
        </section>
      </main>
    );
  }
}
