import { AlertTriangle, XCircle } from "lucide-react";
import { ApiError } from "../../api/client";

interface ErrorAlertProps {
  error: unknown;
  title?: string;
}

export function ErrorAlert({ error, title = "Operation Failed" }: ErrorAlertProps) {
  if (!error) return null;

  const isApi = error instanceof ApiError;
  const message = isApi
    ? error.message
    : error instanceof Error
      ? error.message
      : String(error);
  const code = isApi ? error.code : undefined;
  const recovery = isApi ? error.recovery : undefined;
  const requestId = isApi ? error.requestId : undefined;
  const isGuard = code === "SAFETY_GUARD_BLOCKED" || code === "PATH_OUTSIDE_ALLOWED_ROOTS";

  return (
    <div
      role="alert"
      className={`rounded-lg border p-3.5 text-sm ${
        isGuard
          ? "border-amber-500/40 bg-amber-500/10 text-amber-200 dark:text-amber-200 light:text-amber-900"
          : "border-rose-500/40 bg-rose-500/10 text-rose-700 dark:text-rose-200"
      }`}
    >
      <div className="flex items-start gap-2.5">
        {isGuard ? (
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-500" />
        ) : (
          <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-500" />
        )}
        <div className="min-w-0 flex-1 space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-semibold text-[var(--text-primary)]">{title}</span>
            {code && (
              <span className="font-mono-code rounded bg-black/20 px-1.5 py-0.5 text-[11px] uppercase tracking-wide">
                {code}
              </span>
            )}
          </div>
          <p className="break-words text-[var(--text-primary)]/90">{message}</p>
          {recovery && (
            <p className="text-xs text-[var(--text-secondary)]">
              <span className="font-medium">Recovery:</span> {recovery}
            </p>
          )}
          {requestId && (
            <p className="font-mono-code text-[11px] text-[var(--text-muted)]">
              request_id: {requestId}
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
