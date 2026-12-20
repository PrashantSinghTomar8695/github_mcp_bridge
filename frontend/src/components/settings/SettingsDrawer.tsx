import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Copy, KeyRound, ShieldCheck, Trash2, X } from "lucide-react";
import { apiRequest, bootstrapSession, updateRuntimeSettings } from "../../api/client";
import type { McpConfigSnippetResponse } from "../../api/types";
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

  const mcpSnippetQuery = useQuery({
    queryKey: ["mcp-config-snippet"],
    queryFn: () => apiRequest<McpConfigSnippetResponse>("/session/mcp-config"),
    enabled: settingsOpen,
  });

  const [defaultRepo, setDefaultRepo] = useState("");
  const [rootsText, setRootsText] = useState("");
  const [maxFiles, setMaxFiles] = useState(80);
  const [sessionToken, setSessionToken] = useState("");
  const [persistToEnv, setPersistToEnv] = useState(false);
  const [savedNotice, setSavedNotice] = useState<string | null>(null);
  const [copiedMcp, setCopiedMcp] = useState(false);

  useEffect(() => {
    if (session?.config && settingsOpen) {
      setDefaultRepo(session.config.github_default_repo || "");
      setRootsText((session.config.allowed_repo_roots || []).join("\n"));
      setMaxFiles(session.config.context_max_files || 80);
      setSessionToken("");
      setPersistToEnv(false);
      setSavedNotice(null);
    }
  }, [session, settingsOpen]);

  const mutation = useMutation({
    mutationFn: updateRuntimeSettings,
    onSuccess: async (_data, vars) => {
      setSessionToken("");
      setSavedNotice(
        vars.persist_to_env
          ? "Runtime settings updated and saved to local .env."
          : "Runtime settings updated for this server session.",
      );
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["session-bootstrap"] }),
        queryClient.invalidateQueries({ queryKey: ["github-auth"] }),
        queryClient.invalidateQueries({ queryKey: ["discovered-repos"] }),
        queryClient.invalidateQueries({ queryKey: ["mcp-config-snippet"] }),
        queryClient.invalidateQueries({ queryKey: ["audit-events"] }),
      ]);
    },
  });

  if (!settingsOpen) return null;

  const tokenStatus = session?.config.token_status;

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault();
    setSavedNotice(null);
    const roots = rootsText
      .split(/\r?\n|;/)
      .map((s) => s.trim())
      .filter(Boolean);
    mutation.mutate({
      github_default_repo: defaultRepo,
      allowed_repo_roots: roots,
      context_max_files: Number(maxFiles) || 80,
      session_github_token: sessionToken.trim() || undefined,
      persist_to_env: persistToEnv,
    });
  };

  const handleCopyMcp = async () => {
    if (!mcpSnippetQuery.data?.snippet_json) return;
    try {
      await navigator.clipboard.writeText(mcpSnippetQuery.data.snippet_json);
      setCopiedMcp(true);
      setTimeout(() => setCopiedMcp(false), 1500);
    } catch {
      // Clipboard unavailable
    }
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
              Raw tokens are never sent back to the browser. Overrides live in server memory unless you check &ldquo;Also save to .env&rdquo;.
            </p>
            <div className="space-y-2 pt-1">
              <input
                type="password"
                value={sessionToken}
                onChange={(e) => setSessionToken(e.target.value)}
                placeholder="Optional PAT override (github_pat_...)"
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
              rows={3}
              value={rootsText}
              onChange={(e) => setRootsText(e.target.value)}
              placeholder={"C:/Users/you/projects\nD:/Work"}
              className="telemetry-input font-mono-code w-full px-3 py-2 text-xs"
            />
          </div>

          {/* Default Repo & Max Context Files */}
          <div className="grid grid-cols-3 gap-3">
            <label className="col-span-2 space-y-1 text-xs">
              <span className="font-semibold uppercase tracking-wide text-[var(--text-secondary)]">
                Default Repo
              </span>
              <input
                type="text"
                value={defaultRepo}
                onChange={(e) => setDefaultRepo(e.target.value)}
                placeholder="owner/repository"
                className="telemetry-input font-mono-code w-full px-3 py-2 text-xs"
              />
            </label>
            <label className="space-y-1 text-xs">
              <span className="font-semibold uppercase tracking-wide text-[var(--text-secondary)]">
                Max Files
              </span>
              <input
                type="number"
                min={1}
                max={2000}
                value={maxFiles}
                onChange={(e) => setMaxFiles(Number(e.target.value))}
                className="telemetry-input font-mono-code w-full px-3 py-2 text-xs"
              />
            </label>
          </div>

          {/* Opt-in .env persistence (#1) */}
          <label className="flex cursor-pointer items-start gap-2.5 rounded-lg border border-amber-500/30 bg-amber-500/8 p-3 text-xs">
            <input
              type="checkbox"
              checked={persistToEnv}
              onChange={(e) => setPersistToEnv(e.target.checked)}
              className="mt-0.5 accent-amber-500"
            />
            <span className="text-[var(--text-secondary)]">
              <strong className="text-[var(--text-primary)]">Also save to local .env</strong> — persists token, roots, and default repo across restarts (kept out of Git via .gitignore).
            </span>
          </label>

          {/* Auto-generated mcp.json (#12) */}
          <div className="space-y-2 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3">
            <div className="flex items-center justify-between">
              <span className="font-mono-code text-[11px] font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                IDE MCP Config (mcp.json)
              </span>
              <button
                type="button"
                onClick={handleCopyMcp}
                className="inline-flex items-center gap-1 rounded px-2 py-0.5 text-[11px] text-cyan-500 hover:bg-[var(--bg-elevated)]"
              >
                {copiedMcp ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
                {copiedMcp ? "Copied" : "Copy JSON"}
              </button>
            </div>
            <pre className="font-mono-code max-h-40 overflow-auto text-[10.5px] leading-4 text-[var(--text-muted)]">
              {mcpSnippetQuery.data?.snippet_json || "Loading mcp.json snippet..."}
            </pre>
          </div>

          {mutation.error && <ErrorAlert error={mutation.error} title="Failed to update settings" />}

          {savedNotice && (
            <div className="rounded-lg border border-emerald-500/35 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-600 dark:text-emerald-300">
              {savedNotice}
            </div>
          )}

          <div className="flex justify-end gap-2 pt-1">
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
