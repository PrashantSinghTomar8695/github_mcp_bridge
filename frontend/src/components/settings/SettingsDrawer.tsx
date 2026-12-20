import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { KeyRound, ShieldCheck, Trash2, X } from "lucide-react";
import { bootstrapSession, updateRuntimeSettings } from "../../api/client";
import { useConsole } from "../../context/ConsoleContext";
import { ErrorAlert } from "../common/ErrorAlert";
import { StatusBadge } from "../common/StatusBadge";

export function SettingsDrawer() {
  const { settingsOpen, setSettingsOpen } = useConsole();
  const queryClient = useQueryClient();

  const { data: session } = useQuery({
    queryKey: ["session-bootstrap"],
    queryFn: () => bootstrapSession(),
  });

  const [defaultRepo, setDefaultRepo] = useState("");
  const [rootsText, setRootsText] = useState("");
  const [maxFiles, setMaxFiles] = useState(80);
  const [sessionToken, setSessionToken] = useState("");
  const [savedNotice, setSavedNotice] = useState(false);

  useEffect(() => {
    if (session?.config && settingsOpen) {
      setDefaultRepo(session.config.github_default_repo || "");
      setRootsText((session.config.allowed_repo_roots || []).join("\n"));
      setMaxFiles(session.config.context_max_files || 80);
      setSessionToken("");
      setSavedNotice(false);
    }
  }, [session, settingsOpen]);

  const mutation = useMutation({
    mutationFn: updateRuntimeSettings,
    onSuccess: async () => {
      setSessionToken("");
      setSavedNotice(true);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["session-bootstrap"] }),
        queryClient.invalidateQueries({ queryKey: ["github-auth"] }),
        queryClient.invalidateQueries({ queryKey: ["discovered-repos"] }),
        queryClient.invalidateQueries({ queryKey: ["audit-events"] }),
      ]);
    },
  });

  if (!settingsOpen) return null;

  const tokenStatus = session?.config.token_status;

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault();
    setSavedNotice(false);
    const roots = rootsText
      .split(/\r?\n|;/)
      .map((s) => s.trim())
      .filter(Boolean);
    mutation.mutate({
      github_default_repo: defaultRepo,
      allowed_repo_roots: roots,
      context_max_files: Number(maxFiles) || 80,
      session_github_token: sessionToken.trim() || undefined,
    });
  };

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/60 backdrop-blur-xs">
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Runtime Settings"
        className="flex h-full w-full max-w-md flex-col border-l border-[var(--border-subtle)] bg-[var(--bg-surface)] shadow-2xl"
      >
        <div className="flex items-center justify-between border-b border-[var(--border-subtle)] px-5 py-4">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-cyan-400" />
            <h2 className="text-sm font-semibold uppercase tracking-wider text-[var(--text-primary)]">
              Local Runtime Settings
            </h2>
          </div>
          <button
            type="button"
            aria-label="Close settings"
            onClick={() => setSettingsOpen(false)}
            className="rounded-md p-1 text-[var(--text-muted)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleSave} className="flex-1 space-y-5 overflow-y-auto p-5">
          {/* Token Status */}
          <div className="space-y-2.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-3.5">
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-[var(--text-secondary)]">
                <KeyRound className="h-3.5 w-3.5 text-cyan-400" />
                GitHub Token
              </span>
              <StatusBadge variant={tokenStatus?.configured ? "emerald" : "amber"}>
                {tokenStatus?.configured ? tokenStatus.source : "not set"}
              </StatusBadge>
            </div>
            <p className="font-mono-code text-xs text-[var(--text-muted)]">
              {tokenStatus?.token_hint || "Not configured"}
            </p>
            <p className="text-[11px] text-[var(--text-muted)]">
              Raw tokens are never sent back to the browser. An override entered below lives in server memory only for this session.
            </p>
            <div className="space-y-2 pt-1">
              <input
                type="password"
                value={sessionToken}
                onChange={(e) => setSessionToken(e.target.value)}
                placeholder="Optional in-memory PAT override (github_pat_...)"
                className="telemetry-input font-mono-code w-full px-3 py-2 text-xs"
              />
              {tokenStatus?.source === "session_override" && (
                <button
                  type="button"
                  onClick={() => mutation.mutate({ clear_session_token: true })}
                  className="inline-flex items-center gap-1.5 text-xs text-rose-400 hover:text-rose-300"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                  Clear session token override (revert to .env)
                </button>
              )}
            </div>
          </div>

          {/* Allowed Repo Roots */}
          <div className="space-y-1.5">
            <label className="block text-xs font-semibold uppercase tracking-wide text-[var(--text-secondary)]">
              ALLOWED_REPO_ROOTS (one path per line)
            </label>
            <textarea
              rows={4}
              value={rootsText}
              onChange={(e) => setRootsText(e.target.value)}
              placeholder={"C:/Users/you/projects\nD:/Work"}
              className="telemetry-input font-mono-code w-full px-3 py-2 text-xs"
            />
            <p className="text-[11px] text-[var(--text-muted)]">
              Constrains local Git operations, workspace synthesis, and automatic repository discovery.
            </p>
          </div>

          {/* Default Repo */}
          <div className="space-y-1.5">
            <label className="block text-xs font-semibold uppercase tracking-wide text-[var(--text-secondary)]">
              Default GitHub Repository (owner/repo)
            </label>
            <input
              type="text"
              value={defaultRepo}
              onChange={(e) => setDefaultRepo(e.target.value)}
              placeholder="owner/repository"
              className="telemetry-input font-mono-code w-full px-3 py-2 text-xs"
            />
          </div>

          {/* Max Context Files */}
          <div className="space-y-1.5">
            <label className="block text-xs font-semibold uppercase tracking-wide text-[var(--text-secondary)]">
              CONTEXT_MAX_FILES
            </label>
            <input
              type="number"
              min={1}
              max={2000}
              value={maxFiles}
              onChange={(e) => setMaxFiles(Number(e.target.value))}
              className="telemetry-input font-mono-code w-32 px-3 py-2 text-xs"
            />
          </div>

          {/* Read-only storage info */}
          {session?.config && (
            <div className="space-y-1 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3 font-mono-code text-[11px] text-[var(--text-muted)]">
              <div>API: {session.config.github_api_url}</div>
              <div>DATA_DIR: {session.config.data_dir}</div>
              <div>SCREENSHOT_DIR: {session.config.screenshot_dir}</div>
            </div>
          )}

          {mutation.error && <ErrorAlert error={mutation.error} title="Failed to update settings" />}

          {savedNotice && (
            <div className="rounded-lg border border-emerald-500/35 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-600 dark:text-emerald-300">
              Runtime settings updated for this server session.
            </div>
          )}

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={() => setSettingsOpen(false)}
              className="rounded-lg border border-[var(--border-subtle)] px-3.5 py-2 text-xs font-medium text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)]"
            >
              Close
            </button>
            <button
              type="submit"
              disabled={mutation.isPending}
              className="rounded-lg bg-cyan-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
            >
              {mutation.isPending ? "Saving..." : "Apply Runtime Settings"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
