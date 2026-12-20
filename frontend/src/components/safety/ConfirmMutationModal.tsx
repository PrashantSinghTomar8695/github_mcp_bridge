import React, { useEffect, useState } from "react";
import { ShieldAlert, X } from "lucide-react";
import { ErrorAlert } from "../common/ErrorAlert";

interface ConfirmMutationModalProps {
  open: boolean;
  title: string;
  warning: string;
  confirmLabel?: string;
  checkboxLabel?: string;
  expiresAt?: string | null;
  isSubmitting: boolean;
  error?: unknown;
  onClose: () => void;
  onConfirm: () => void;
  children: React.ReactNode;
}

export function ConfirmMutationModal({
  open,
  title,
  warning,
  confirmLabel = "Confirm & Execute",
  checkboxLabel = "I have reviewed the preview and explicitly confirm executing this action.",
  expiresAt,
  isSubmitting,
  error,
  onClose,
  onConfirm,
  children,
}: ConfirmMutationModalProps) {
  const [checked, setChecked] = useState(false);

  useEffect(() => {
    if (open) {
      setChecked(false);
    }
  }, [open]);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-xs"
      role="dialog"
      aria-modal="true"
      aria-labelledby="confirm-modal-title"
    >
      <div className="telemetry-panel flex max-h-[90vh] w-full max-w-3xl flex-col overflow-hidden shadow-2xl">
        <div className="flex items-center justify-between border-b border-[var(--border-subtle)] px-5 py-4">
          <div className="flex items-center gap-2.5">
            <ShieldAlert className="h-5 w-5 text-amber-500" />
            <h2 id="confirm-modal-title" className="text-base font-semibold text-[var(--text-primary)]">
              {title}
            </h2>
          </div>
          <button
            type="button"
            aria-label="Close confirmation dialog"
            onClick={onClose}
            disabled={isSubmitting}
            className="rounded-md p-1 text-[var(--text-muted)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 space-y-4 overflow-y-auto p-5">
          <div className="rounded-lg border border-amber-500/35 bg-amber-500/10 px-3.5 py-2.5 text-xs text-amber-800 dark:text-amber-200">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span>{warning}</span>
              {expiresAt && (
                <span className="font-mono-code text-[11px] opacity-80">
                  token expires: {new Date(expiresAt).toLocaleTimeString()}
                </span>
              )}
            </div>
          </div>

          {children}

          {Boolean(error) && <ErrorAlert error={error} title="Execution Blocked or Failed" />}

          <label className="flex cursor-pointer items-start gap-2.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-3 text-sm">
            <input
              type="checkbox"
              checked={checked}
              onChange={(e) => setChecked(e.target.checked)}
              disabled={isSubmitting}
              className="mt-0.5 h-4 w-4 accent-cyan-500"
            />
            <span className="text-[var(--text-primary)]">{checkboxLabel}</span>
          </label>
        </div>

        <div className="flex items-center justify-end gap-2.5 border-t border-[var(--border-subtle)] bg-[var(--bg-elevated)]/60 px-5 py-3.5">
          <button
            type="button"
            onClick={onClose}
            disabled={isSubmitting}
            className="rounded-lg border border-[var(--border-subtle)] px-3.5 py-2 text-sm font-medium text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)]"
          >
            Cancel
          </button>
          <button
            type="button"
            disabled={!checked || isSubmitting}
            onClick={onConfirm}
            className="rounded-lg bg-cyan-500 px-4 py-2 text-sm font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:cursor-not-allowed disabled:opacity-45"
          >
            {isSubmitting ? "Executing..." : confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}
