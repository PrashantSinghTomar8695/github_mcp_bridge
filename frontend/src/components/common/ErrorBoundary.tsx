import React from "react";

interface State {
  hasError: boolean;
  error: Error | null;
}

export class ErrorBoundary extends React.Component<{ children: React.ReactNode }, State> {
  constructor(props: { children: React.ReactNode }) {
    super(props);
    this.state = { hasError: false, error: null };
  }

  static getDerivedStateFromError(error: Error): State {
    return { hasError: true, error };
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="flex min-h-screen items-center justify-center p-6">
          <div className="telemetry-panel max-w-lg p-6 space-y-3">
            <h1 className="font-mono-code text-base font-semibold text-rose-400">
              CONSOLE_RENDER_ERROR
            </h1>
            <p className="text-sm text-[var(--text-secondary)]">
              {this.state.error?.message || "An unexpected UI error occurred."}
            </p>
            <button
              type="button"
              onClick={() => window.location.reload()}
              className="rounded-md bg-cyan-500/20 px-3 py-1.5 text-sm font-medium text-cyan-300 hover:bg-cyan-500/30"
            >
              Reload Telemetry Console
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
