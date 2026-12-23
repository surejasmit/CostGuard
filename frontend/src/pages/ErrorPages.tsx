import { Component, type ErrorInfo, type ReactNode } from "react";
import { Link, MemoryRouter } from "react-router-dom";
import { MarketingShell } from "@/components/MarketingChrome";

export function NotFoundPage() {
  return (
    <MarketingShell>
      <div className="max-w-xl mx-auto px-4 sm:px-6 py-24 text-center space-y-5">
        <p className="font-mono text-xs font-bold uppercase tracking-widest text-primary">HTTP 404</p>
        <h1 className="cg-font-display text-3xl sm:text-4xl font-bold text-foreground">
          Page not found
        </h1>
        <p className="text-sm text-muted-foreground leading-relaxed">
          The route you requested does not exist or moved. Check the URL or return to the overview.
        </p>
        <div className="flex flex-wrap items-center justify-center gap-3 pt-2">
          <Link
            to="/"
            className="inline-flex items-center min-h-[40px] rounded-full bg-primary px-5 py-2 text-xs sm:text-sm font-semibold text-primary-foreground hover:opacity-90"
          >
            Back to home
          </Link>
          <Link
            to="/docs"
            className="inline-flex items-center min-h-[40px] rounded-full border border-input bg-card px-5 py-2 text-xs sm:text-sm font-semibold text-foreground hover:bg-muted"
          >
            Open documentation
          </Link>
        </div>
      </div>
    </MarketingShell>
  );
}

export function ServerErrorPage({ message }: { message?: string }) {
  return (
    <MarketingShell>
      <div className="max-w-xl mx-auto px-4 sm:px-6 py-24 text-center space-y-5">
        <p className="font-mono text-xs font-bold uppercase tracking-widest text-destructive">
          HTTP 500
        </p>
        <h1 className="cg-font-display text-3xl sm:text-4xl font-bold text-foreground">
          Something broke in the UI
        </h1>
        <p className="text-sm text-muted-foreground leading-relaxed">
          {message || "An unexpected client error prevented this view from rendering. Your AWS resources and database state were not modified."}
        </p>
        <div className="flex flex-wrap items-center justify-center gap-3 pt-2">
          <button
            type="button"
            onClick={() => window.location.assign("/")}
            className="inline-flex items-center min-h-[40px] rounded-full bg-primary px-5 py-2 text-xs sm:text-sm font-semibold text-primary-foreground hover:opacity-90 cursor-pointer"
          >
            Reload application
          </button>
          <Link
            to="/status"
            className="inline-flex items-center min-h-[40px] rounded-full border border-input bg-card px-5 py-2 text-xs sm:text-sm font-semibold text-foreground hover:bg-muted"
          >
            Check system status
          </Link>
        </div>
      </div>
    </MarketingShell>
  );
}

interface BoundaryState {
  hasError: boolean;
  errorMessage?: string;
}

export class AppErrorBoundary extends Component<{ children: ReactNode }, BoundaryState> {
  state: BoundaryState = { hasError: false };

  static getDerivedStateFromError(error: Error): BoundaryState {
    return { hasError: true, errorMessage: error.message };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error("CostGuard UI ErrorBoundary:", error, info.componentStack);
  }

  render() {
    if (this.state.hasError) {
      return (
        <MemoryRouter>
          <ServerErrorPage message={this.state.errorMessage} />
        </MemoryRouter>
      );
    }
    return this.props.children;
  }
}
