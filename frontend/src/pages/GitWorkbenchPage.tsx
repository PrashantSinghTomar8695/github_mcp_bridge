import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  Archive,
  ArrowDownToLine,
  ArrowUpFromLine,
  CheckSquare,
  GitBranch,
  GitCommitHorizontal,
  History,
  KeyRound,
  Link2,
  RefreshCw,
  ShieldAlert,
} from "lucide-react";
import { apiRequest } from "../api/client";
import type {
  GitAuthStatusResult,
  GitBranchListResult,
  GitBranchPreview,
  GitCommitPreview,
  GitCommitResult,
  GitLogEntry,
  GitPullPreview,
  GitPullResult,
  GitPushPreview,
  GitPushResult,
  GitRemotePreview,
  GitStashPreview,
  GitStatusResult,
} from "../api/types";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { StatusBadge } from "../components/common/StatusBadge";
import { UnifiedDiffViewer } from "../components/diff/UnifiedDiffViewer";
import { ConfirmMutationModal } from "../components/safety/ConfirmMutationModal";
import { useConsole } from "../context/ConsoleContext";

export function GitWorkbenchPage() {
  const { selectedRepoPath, setSelectedRepoPath } = useConsole();
  const queryClient = useQueryClient();
  const [repoInput, setRepoInput] = useState(selectedRepoPath);

  useEffect(() => {
    setRepoInput(selectedRepoPath);
  }, [selectedRepoPath]);

  const activeRepo = selectedRepoPath.trim();

  const statusQuery = useQuery({
    queryKey: ["git-status", activeRepo],
    queryFn: () =>
      apiRequest<GitStatusResult>("/git/status", {
        method: "POST",
        body: { repo_path: activeRepo },
      }),
    enabled: Boolean(activeRepo),
    retry: false,
  });

  const authQuery = useQuery({
    queryKey: ["git-auth", activeRepo],
    queryFn: () =>
      apiRequest<GitAuthStatusResult>("/git/auth-status", {
        method: "POST",
        body: { repo_path: activeRepo },
      }),
    enabled: Boolean(activeRepo),
    retry: false,
  });

  const branchesQuery = useQuery({
    queryKey: ["git-branches", activeRepo],
    queryFn: () =>
      apiRequest<GitBranchListResult>("/git/branches", {
        method: "POST",
        body: { repo_path: activeRepo },
      }),
    enabled: Boolean(activeRepo),
    retry: false,
  });

  const logQuery = useQuery({
    queryKey: ["git-log", activeRepo],
    queryFn: () =>
      apiRequest<GitLogEntry[]>("/git/log?limit=15", {
        method: "POST",
        body: { repo_path: activeRepo },
      }),
    enabled: Boolean(activeRepo),
    retry: false,
  });

  // ---- #4 & #11 Branch, Remote, Inline Diff, Stash ----
  const [branchInput, setBranchInput] = useState("");
  const [branchCreate, setBranchCreate] = useState(false);
  const [branchPreview, setBranchPreview] = useState<GitBranchPreview | null>(null);
  const [remoteName, setRemoteName] = useState("origin");
  const [remoteUrl, setRemoteUrl] = useState("");
  const [remotePreview, setRemotePreview] = useState<GitRemotePreview | null>(null);
  const [stashMessage, setStashMessage] = useState("");
  const [stashPreview, setStashPreview] = useState<GitStashPreview | null>(null);
  const [inlineDiffTitle, setInlineDiffTitle] = useState<string | null>(null);
  const [inlineDiffText, setInlineDiffText] = useState<string>("");

  const previewBranch = useMutation({
    mutationFn: () =>
      apiRequest<GitBranchPreview>("/git/branches/preview", {
        method: "POST",
        body: { repo_path: activeRepo, branch: branchInput, create: branchCreate },
      }),
    onSuccess: (res) => setBranchPreview(res),
  });
  const execBranch = useMutation({
    mutationFn: (token: string) =>
      apiRequest("/git/branches/execute", { method: "POST", body: { preview_token: token, confirm: true } }),
    onSuccess: () => {
      setBranchPreview(null);
      setBranchInput("");
      refreshAll();
    },
  });

  const previewRemote = useMutation({
    mutationFn: () =>
      apiRequest<GitRemotePreview>("/git/remotes/preview", {
        method: "POST",
        body: { repo_path: activeRepo, name: remoteName, url: remoteUrl },
      }),
    onSuccess: (res) => setRemotePreview(res),
  });
  const execRemote = useMutation({
    mutationFn: (token: string) =>
      apiRequest("/git/remotes/execute", { method: "POST", body: { preview_token: token, confirm: true } }),
    onSuccess: () => {
      setRemotePreview(null);
      setRemoteUrl("");
      refreshAll();
    },
  });

  const previewStash = useMutation({
    mutationFn: (action: "push" | "pop") =>
      apiRequest<GitStashPreview>("/git/stash/preview", {
        method: "POST",
        body: { repo_path: activeRepo, action, message: stashMessage.trim() || undefined },
      }),
    onSuccess: (res) => setStashPreview(res),
  });
  const execStash = useMutation({
    mutationFn: (token: string) =>
      apiRequest("/git/stash/execute", { method: "POST", body: { preview_token: token, confirm: true } }),
    onSuccess: () => {
      setStashPreview(null);
      setStashMessage("");
      refreshAll();
    },
  });

  const inspectFileDiff = useMutation({
    mutationFn: (path: string) =>
      apiRequest<{ path: string; diff: string }>("/git/diff/file", {
        method: "POST",
        body: { repo_path: activeRepo, path },
      }),
    onSuccess: (res) => {
      setInlineDiffTitle(`File diff: ${res.path}`);
      setInlineDiffText(res.diff);
    },
  });

  const inspectCommitDiff = useMutation({
    mutationFn: (sha: string) =>
      apiRequest<{ sha: string; diff: string }>("/git/diff/commit", {
        method: "POST",
        body: { repo_path: activeRepo, sha },
      }),
    onSuccess: (res) => {
      setInlineDiffTitle(`Commit ${res.sha.slice(0, 8)}`);
      setInlineDiffText(res.diff);
    },
  });

  // ---- Explicit Stage & Commit ----
  const [selectedFiles, setSelectedFiles] = useState<string[]>([]);
  const [commitMessage, setCommitMessage] = useState("");
  const [commitPreview, setCommitPreview] = useState<GitCommitPreview | null>(null);
  const [commitResult, setCommitResult] = useState<GitCommitResult | null>(null);

  useEffect(() => {
    setSelectedFiles([]);
    setCommitResult(null);
    setPullResult(null);
    setPushResult(null);
  }, [activeRepo]);

  const toggleFile = (path: string) => {
    setSelectedFiles((prev) =>
      prev.includes(path) ? prev.filter((p) => p !== path) : [...prev, path],
    );
  };

  const previewCommit = useMutation({
    mutationFn: () =>
      apiRequest<GitCommitPreview>("/git/commit/preview", {
        method: "POST",
        body: { repo_path: activeRepo, paths: selectedFiles, message: commitMessage },
      }),
    onSuccess: (res) => {
      setCommitResult(null);
      setCommitPreview(res);
    },
  });

  const executeCommit = useMutation({
    mutationFn: (previewToken: string) =>
      apiRequest<GitCommitResult>("/git/commit/execute", {
        method: "POST",
        body: { preview_token: previewToken, confirm: true },
      }),
    onSuccess: (res) => {
      setCommitPreview(null);
      setCommitResult(res);
      setSelectedFiles([]);
      setCommitMessage("");
      queryClient.invalidateQueries({ queryKey: ["git-status", activeRepo] });
      queryClient.invalidateQueries({ queryKey: ["discovered-repos"] });
      queryClient.invalidateQueries({ queryKey: ["audit-events"] });
    },
  });

  // ---- Safe Pull ----
  const [pullRemote, setPullRemote] = useState("origin");
  const [pullBranch, setPullBranch] = useState("");
  const [pullStrategy, setPullStrategy] = useState<"ff-only" | "rebase">("ff-only");
  const [pullPreview, setPullPreview] = useState<GitPullPreview | null>(null);
  const [pullResult, setPullResult] = useState<GitPullResult | null>(null);

  const previewPull = useMutation({
    mutationFn: () =>
      apiRequest<GitPullPreview>("/git/pull/preview", {
        method: "POST",
        body: {
          repo_path: activeRepo,
          remote: pullRemote.trim() || "origin",
          branch: pullBranch.trim() || undefined,
          strategy: pullStrategy,
        },
      }),
    onSuccess: (res) => {
      setPullResult(null);
      setPullPreview(res);
    },
  });

  const executePull = useMutation({
    mutationFn: (previewToken: string) =>
      apiRequest<GitPullResult>("/git/pull/execute", {
        method: "POST",
        body: { preview_token: previewToken, confirm: true },
      }),
    onSuccess: (res) => {
      setPullPreview(null);
      setPullResult(res);
      queryClient.invalidateQueries({ queryKey: ["git-status", activeRepo] });
      queryClient.invalidateQueries({ queryKey: ["audit-events"] });
    },
  });

  // ---- Safe Push (No force push) ----
  const [pushRemote, setPushRemote] = useState("origin");
  const [pushBranch, setPushBranch] = useState("");
  const [allowMainPush, setAllowMainPush] = useState(false);
  const [pushPreview, setPushPreview] = useState<GitPushPreview | null>(null);
  const [pushResult, setPushResult] = useState<GitPushResult | null>(null);

  const previewPush = useMutation({
    mutationFn: () =>
      apiRequest<GitPushPreview>("/git/push/preview", {
        method: "POST",
        body: {
          repo_path: activeRepo,
          remote: pushRemote.trim() || "origin",
          branch: pushBranch.trim() || undefined,
          allow_main_push: allowMainPush,
        },
      }),
    onSuccess: (res) => {
      setPushResult(null);
      setPushPreview(res);
    },
  });

  const executePush = useMutation({
    mutationFn: (previewToken: string) =>
      apiRequest<GitPushResult>("/git/push/execute", {
        method: "POST",
        body: { preview_token: previewToken, confirm: true },
      }),
    onSuccess: (res) => {
      setPushPreview(null);
      setPushResult(res);
      queryClient.invalidateQueries({ queryKey: ["git-status", activeRepo] });
      queryClient.invalidateQueries({ queryKey: ["audit-events"] });
    },
  });

  const refreshAll = () => {
    statusQuery.refetch();
    authQuery.refetch();
    branchesQuery.refetch();
    logQuery.refetch();
    queryClient.invalidateQueries({ queryKey: ["discovered-repos"] });
    queryClient.invalidateQueries({ queryKey: ["audit-events"] });
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Safe Git Workbench</h1>
          <p className="text-sm text-[var(--text-secondary)]">
            Explicit-path staging, ff-only/rebase pull with conflict guidance, and non-force push with branch-protection checks.
          </p>
        </div>
        {activeRepo && (
          <button
            type="button"
            onClick={refreshAll}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-2 text-xs font-medium text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)]"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${statusQuery.isFetching ? "animate-spin" : ""}`} />
            Refresh Status
          </button>
        )}
      </div>

      {/* Repository Path Selector */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          setSelectedRepoPath(repoInput.trim());
        }}
        className="telemetry-panel flex flex-wrap items-center gap-2.5 p-4"
      >
        <input
          type="text"
          value={repoInput}
          onChange={(e) => setRepoInput(e.target.value)}
          placeholder="Select a discovered repo from the sidebar or enter a local Git repo path"
          className="telemetry-input font-mono-code min-w-64 flex-1 px-3 py-2 text-xs"
        />
        <button
          type="submit"
          className="rounded-lg bg-cyan-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400"
        >
          Inspect Repository
        </button>
      </form>

      {!activeRepo ? (
        <div className="telemetry-panel p-8 text-center text-sm text-[var(--text-muted)]">
          Pick a repository from the <strong>Local Repos</strong> sidebar or paste a local Git working tree path above.
        </div>
      ) : (
        <>
          {statusQuery.error && <ErrorAlert error={statusQuery.error} title="Git status failed" />}

          {statusQuery.data && (
            <>
              {/* Repo Summary + Auth */}
              <div className="grid gap-4 lg:grid-cols-2">
                <section className="telemetry-panel space-y-3 p-4">
                  <div className="flex items-center justify-between">
                    <span className="flex items-center gap-2 text-sm font-semibold">
                      <GitBranch className="h-4 w-4 text-cyan-400" />
                      Working Tree Status
                    </span>
                    <div className="flex items-center gap-1.5">
                      <StatusBadge variant="cyan">{statusQuery.data.branch || "(detached)"}</StatusBadge>
                      <StatusBadge variant={statusQuery.data.clean ? "emerald" : "amber"}>
                        {statusQuery.data.clean ? "clean" : `${statusQuery.data.files.length} changed`}
                      </StatusBadge>
                    </div>
                  </div>
                  <div className="font-mono-code truncate text-xs text-[var(--text-muted)]">
                    {statusQuery.data.path}
                  </div>
                  <pre className="font-mono-code max-h-36 overflow-auto rounded-lg bg-[var(--bg-canvas)] p-2.5 text-[11px] text-[var(--text-secondary)]">
                    {statusQuery.data.status || "Working tree clean"}
                  </pre>
                </section>

                <section className="telemetry-panel space-y-3 p-4">
                  <div className="flex items-center justify-between">
                    <span className="flex items-center gap-2 text-sm font-semibold">
                      <KeyRound className="h-4 w-4 text-emerald-400" />
                      Remote & Credential Configuration
                    </span>
                    {authQuery.data && (
                      <StatusBadge variant={authQuery.data.credential_helper_configured ? "emerald" : "amber"}>
                        helper: {authQuery.data.credential_helper_configured ? "configured" : "none"}
                      </StatusBadge>
                    )}
                  </div>
                  {authQuery.data?.remotes.length ? (
                    <div className="space-y-1.5">
                      {authQuery.data.remotes.map((r) => (
                        <div
                          key={r.name}
                          className="flex items-center justify-between gap-2 rounded-md bg-[var(--bg-elevated)] px-2.5 py-1.5 text-xs"
                        >
                          <span className="font-mono-code font-semibold">{r.name}</span>
                          <span className="font-mono-code truncate text-[var(--text-secondary)]">{r.url}</span>
                          <StatusBadge variant="neutral">{r.transport}</StatusBadge>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <p className="text-xs text-[var(--text-muted)]">No remotes configured.</p>
                  )}
                  <p className="text-[11px] text-[var(--text-muted)]">
                    {authQuery.data?.note || "Embedded URL credentials are always redacted."}
                  </p>
                </section>
              </div>

              {/* Explicit-Path Stage & Commit */}
              <section className="telemetry-panel space-y-4 p-5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h2 className="flex items-center gap-2 text-base font-semibold">
                      <GitCommitHorizontal className="h-4 w-4 text-cyan-400" />
                      Explicit-Path Stage & Commit
                    </h2>
                    <p className="text-xs text-[var(--text-secondary)]">
                      Only explicitly checked paths are staged — <code className="font-mono-code">git add .</code> is never run implicitly.
                    </p>
                  </div>
                  <StatusBadge variant="neutral">{selectedFiles.length} selected</StatusBadge>
                </div>

                {statusQuery.data.files.length === 0 ? (
                  <p className="text-xs text-[var(--text-muted)]">No modified or untracked files to stage.</p>
                ) : (
                  <div className="max-h-56 divide-y divide-[var(--border-subtle)] overflow-y-auto rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)]">
                    {statusQuery.data.files.map((file) => {
                      const checked = selectedFiles.includes(file.path);
                      return (
                        <div
                          key={file.path}
                          className="flex items-center justify-between gap-3 px-3 py-2 text-xs hover:bg-[var(--bg-elevated)]/60"
                        >
                          <label className="flex min-w-0 flex-1 cursor-pointer items-center gap-2.5">
                            <input
                              type="checkbox"
                              checked={checked}
                              onChange={() => toggleFile(file.path)}
                              className="h-4 w-4 accent-cyan-500"
                            />
                            <span className="font-mono-code truncate">{file.path}</span>
                          </label>
                          <div className="flex items-center gap-2">
                            <button
                              type="button"
                              onClick={() => inspectFileDiff.mutate(file.path)}
                              className="font-mono-code text-[11px] text-cyan-500 hover:underline"
                            >
                              diff
                            </button>
                            <StatusBadge variant={file.untracked ? "amber" : "cyan"}>
                              {file.untracked ? "untracked" : `${file.index_status}${file.worktree_status}`.trim()}
                            </StatusBadge>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}

                <div className="flex flex-wrap gap-2.5">
                  <input
                    type="text"
                    value={commitMessage}
                    onChange={(e) => setCommitMessage(e.target.value)}
                    placeholder="Commit message (required)"
                    className="telemetry-input min-w-64 flex-1 px-3 py-2 text-xs"
                  />
                  <button
                    type="button"
                    onClick={() => previewCommit.mutate()}
                    disabled={selectedFiles.length === 0 || !commitMessage.trim() || previewCommit.isPending}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-cyan-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-45"
                  >
                    <CheckSquare className="h-3.5 w-3.5" />
                    {previewCommit.isPending ? "Previewing..." : "Preview Diff & Commit"}
                  </button>
                </div>

                {previewCommit.error && <ErrorAlert error={previewCommit.error} title="Commit preview failed" />}
                {commitResult && (
                  <div className="rounded-lg border border-emerald-500/35 bg-emerald-500/10 p-3 text-xs text-emerald-700 dark:text-emerald-200">
                    Committed <span className="font-mono-code">{commitResult.commit_sha.slice(0, 8)}</span> on{" "}
                    <span className="font-mono-code">{commitResult.branch}</span>.
                  </div>
                )}
              </section>

              {/* Pull + Push Side by Side */}
              <div className="grid gap-4 lg:grid-cols-2">
                {/* Pull */}
                <section className="telemetry-panel space-y-3.5 p-5">
                  <h2 className="flex items-center gap-2 text-base font-semibold">
                    <ArrowDownToLine className="h-4 w-4 text-emerald-400" />
                    Safe Pull
                  </h2>
                  <div className="grid gap-2.5 sm:grid-cols-3">
                    <input
                      type="text"
                      value={pullRemote}
                      onChange={(e) => setPullRemote(e.target.value)}
                      placeholder="origin"
                      className="telemetry-input font-mono-code px-2.5 py-1.5 text-xs"
                    />
                    <input
                      type="text"
                      value={pullBranch}
                      onChange={(e) => setPullBranch(e.target.value)}
                      placeholder={statusQuery.data.branch || "branch"}
                      className="telemetry-input font-mono-code px-2.5 py-1.5 text-xs"
                    />
                    <select
                      value={pullStrategy}
                      onChange={(e) => setPullStrategy(e.target.value as "ff-only" | "rebase")}
                      className="telemetry-input px-2.5 py-1.5 text-xs"
                    >
                      <option value="ff-only">ff-only (default)</option>
                      <option value="rebase">rebase</option>
                    </select>
                  </div>
                  <button
                    type="button"
                    onClick={() => previewPull.mutate()}
                    disabled={previewPull.isPending}
                    className="rounded-lg border border-emerald-500/35 bg-emerald-500/12 px-4 py-2 text-xs font-semibold text-emerald-700 hover:bg-emerald-500/20 dark:text-emerald-300"
                  >
                    {previewPull.isPending ? "Previewing..." : "Preview Pull"}
                  </button>
                  {previewPull.error && <ErrorAlert error={previewPull.error} title="Pull preview failed" />}
                  {pullResult && (
                    <div
                      className={`rounded-lg border p-3 text-xs ${
                        pullResult.pulled
                          ? "border-emerald-500/35 bg-emerald-500/10 text-emerald-700 dark:text-emerald-200"
                          : "border-rose-500/40 bg-rose-500/10 text-rose-700 dark:text-rose-200"
                      }`}
                    >
                      {pullResult.pulled ? (
                        <div className="font-mono-code whitespace-pre-wrap">
                          {pullResult.stdout || "Already up to date."}
                        </div>
                      ) : (
                        <div className="space-y-1.5">
                          <div className="font-semibold">Pull Failed / Conflict Detected</div>
                          <div className="font-mono-code">{pullResult.error}</div>
                          {pullResult.recovery && <div>Recovery: {pullResult.recovery}</div>}
                        </div>
                      )}
                    </div>
                  )}
                </section>

                {/* Push */}
                <section className="telemetry-panel space-y-3.5 p-5">
                  <div className="flex items-center justify-between">
                    <h2 className="flex items-center gap-2 text-base font-semibold">
                      <ArrowUpFromLine className="h-4 w-4 text-amber-400" />
                      Non-Force Push
                    </h2>
                    <StatusBadge variant="amber">No --force</StatusBadge>
                  </div>
                  <div className="grid gap-2.5 sm:grid-cols-2">
                    <input
                      type="text"
                      value={pushRemote}
                      onChange={(e) => setPushRemote(e.target.value)}
                      placeholder="origin"
                      className="telemetry-input font-mono-code px-2.5 py-1.5 text-xs"
                    />
                    <input
                      type="text"
                      value={pushBranch}
                      onChange={(e) => setPushBranch(e.target.value)}
                      placeholder={statusQuery.data.branch || "branch"}
                      className="telemetry-input font-mono-code px-2.5 py-1.5 text-xs"
                    />
                  </div>
                  <label className="flex items-center gap-2 text-xs text-[var(--text-secondary)]">
                    <input
                      type="checkbox"
                      checked={allowMainPush}
                      onChange={(e) => setAllowMainPush(e.target.checked)}
                      className="accent-amber-500"
                    />
                    <ShieldAlert className="h-3.5 w-3.5 text-amber-400" />
                    Allow push to <code className="font-mono-code">main</code> / <code className="font-mono-code">master</code>
                  </label>
                  <button
                    type="button"
                    onClick={() => previewPush.mutate()}
                    disabled={previewPush.isPending}
                    className="rounded-lg border border-amber-500/40 bg-amber-500/12 px-4 py-2 text-xs font-semibold text-amber-800 hover:bg-amber-500/20 dark:text-amber-300"
                  >
                    {previewPush.isPending ? "Running --dry-run..." : "Preview Push (--dry-run)"}
                  </button>
                  {previewPush.error && <ErrorAlert error={previewPush.error} title="Push preview blocked or failed" />}
                  {pushResult && (
                    <div className="rounded-lg border border-emerald-500/35 bg-emerald-500/10 p-3 text-xs text-emerald-700 dark:text-emerald-200">
                      Pushed <span className="font-mono-code">{pushResult.commit_sha.slice(0, 8)}</span> to{" "}
                      <span className="font-mono-code">
                        {pushResult.remote}/{pushResult.branch}
                      </span>
                      .
                    </div>
                  )}
                </section>
              </div>
              {/* Inline File / Commit Diff Viewer (#11) */}
              {inlineDiffTitle && (
                <section className="telemetry-panel space-y-2 p-4">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-mono-code font-semibold">{inlineDiffTitle}</span>
                    <button
                      type="button"
                      onClick={() => setInlineDiffTitle(null)}
                      className="text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                    >
                      Close
                    </button>
                  </div>
                  <UnifiedDiffViewer diff={inlineDiffText} />
                </section>
              )}

              {/* Branch Switcher, Remote Config & Safe Stash (#4, #11) */}
              <div className="grid gap-4 lg:grid-cols-3">
                <section className="telemetry-panel space-y-3 p-4">
                  <h2 className="flex items-center gap-2 text-sm font-semibold">
                    <GitBranch className="h-4 w-4 text-cyan-400" />
                    Branches
                  </h2>
                  <div className="flex flex-wrap gap-1.5">
                    {(branchesQuery.data?.branches ?? []).map((br) => (
                      <button
                        key={br}
                        type="button"
                        onClick={() => {
                          setBranchInput(br);
                          setBranchCreate(false);
                        }}
                        className={`font-mono-code rounded border px-2 py-0.5 text-[11px] ${
                          br === branchesQuery.data?.current
                            ? "border-cyan-500/40 bg-cyan-500/15 text-cyan-400"
                            : "border-[var(--border-subtle)] text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)]"
                        }`}
                      >
                        {br}
                      </button>
                    ))}
                  </div>
                  <input
                    type="text"
                    value={branchInput}
                    onChange={(e) => setBranchInput(e.target.value)}
                    placeholder="Branch name"
                    className="telemetry-input font-mono-code w-full px-2.5 py-1.5 text-xs"
                  />
                  <label className="flex items-center gap-2 text-xs text-[var(--text-secondary)]">
                    <input
                      type="checkbox"
                      checked={branchCreate}
                      onChange={(e) => setBranchCreate(e.target.checked)}
                      className="accent-cyan-500"
                    />
                    Create new branch (-b)
                  </label>
                  {previewBranch.error && <ErrorAlert error={previewBranch.error} />}
                  <button
                    type="button"
                    disabled={!branchInput.trim() || previewBranch.isPending}
                    onClick={() => previewBranch.mutate()}
                    className="rounded-lg bg-cyan-500/15 px-3 py-1.5 text-xs font-semibold text-cyan-500 hover:bg-cyan-500/25 disabled:opacity-45"
                  >
                    Preview Checkout
                  </button>
                </section>

                <section className="telemetry-panel space-y-3 p-4">
                  <h2 className="flex items-center gap-2 text-sm font-semibold">
                    <Link2 className="h-4 w-4 text-emerald-400" />
                    Configure Remote
                  </h2>
                  <input
                    type="text"
                    value={remoteName}
                    onChange={(e) => setRemoteName(e.target.value)}
                    placeholder="origin"
                    className="telemetry-input font-mono-code w-full px-2.5 py-1.5 text-xs"
                  />
                  <input
                    type="text"
                    value={remoteUrl}
                    onChange={(e) => setRemoteUrl(e.target.value)}
                    placeholder="https://github.com/owner/repo.git"
                    className="telemetry-input font-mono-code w-full px-2.5 py-1.5 text-xs"
                  />
                  {previewRemote.error && <ErrorAlert error={previewRemote.error} />}
                  <button
                    type="button"
                    disabled={!remoteName.trim() || !remoteUrl.trim() || previewRemote.isPending}
                    onClick={() => previewRemote.mutate()}
                    className="rounded-lg border border-emerald-500/35 bg-emerald-500/12 px-3 py-1.5 text-xs font-semibold text-emerald-700 hover:bg-emerald-500/20 dark:text-emerald-300 disabled:opacity-45"
                  >
                    Preview Remote Add/Update
                  </button>
                </section>

                <section className="telemetry-panel space-y-3 p-4">
                  <h2 className="flex items-center gap-2 text-sm font-semibold">
                    <Archive className="h-4 w-4 text-amber-400" />
                    Safe Stash
                  </h2>
                  <input
                    type="text"
                    value={stashMessage}
                    onChange={(e) => setStashMessage(e.target.value)}
                    placeholder="Optional stash note"
                    className="telemetry-input w-full px-2.5 py-1.5 text-xs"
                  />
                  {previewStash.error && <ErrorAlert error={previewStash.error} />}
                  <div className="flex gap-2">
                    <button
                      type="button"
                      onClick={() => previewStash.mutate("push")}
                      className="flex-1 rounded-lg border border-amber-500/35 bg-amber-500/12 px-3 py-1.5 text-xs font-semibold text-amber-700 dark:text-amber-300"
                    >
                      Stash Push
                    </button>
                    <button
                      type="button"
                      onClick={() => previewStash.mutate("pop")}
                      className="flex-1 rounded-lg border border-[var(--border-subtle)] px-3 py-1.5 text-xs font-medium text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)]"
                    >
                      Stash Pop
                    </button>
                  </div>
                </section>
              </div>

              {/* Recent Commits Log (#11) */}
              <section className="telemetry-panel space-y-3 p-5">
                <h2 className="flex items-center gap-2 text-sm font-semibold">
                  <History className="h-4 w-4 text-cyan-400" />
                  Recent Commits (click to inspect diff)
                </h2>
                {Array.isArray(logQuery.data) && logQuery.data.length > 0 ? (
                  <div className="divide-y divide-[var(--border-subtle)]">
                    {logQuery.data.map((entry) => (
                      <button
                        key={entry.sha}
                        type="button"
                        onClick={() => inspectCommitDiff.mutate(entry.sha)}
                        className="flex w-full items-center justify-between gap-3 py-2 text-left text-xs hover:bg-[var(--bg-elevated)]/40"
                      >
                        <div className="flex min-w-0 items-center gap-2.5">
                          <span className="font-mono-code text-cyan-500">{entry.short_sha}</span>
                          <span className="truncate font-medium text-[var(--text-primary)]">{entry.subject}</span>
                        </div>
                        <span className="font-mono-code shrink-0 text-[11px] text-[var(--text-muted)]">
                          {entry.author} • {entry.date}
                        </span>
                      </button>
                    ))}
                  </div>
                ) : (
                  <p className="text-xs text-[var(--text-muted)]">No commits found.</p>
                )}
              </section>
            </>
          )}
        </>
      )}

      {/* Commit Confirmation Modal */}
      <ConfirmMutationModal
        open={Boolean(commitPreview)}
        title="Confirm Explicit Stage & Commit"
        warning={commitPreview?.warning || "Review staged file scope before committing."}
        confirmLabel="Stage & Commit"
        expiresAt={commitPreview?.expires_at}
        isSubmitting={executeCommit.isPending}
        error={executeCommit.error}
        onClose={() => setCommitPreview(null)}
        onConfirm={() => {
          if (commitPreview) executeCommit.mutate(commitPreview.preview_token);
        }}
      >
        {commitPreview && (
          <div className="space-y-3">
            {commitPreview.safety_warnings?.length > 0 && (
              <div
                role="alert"
                className="rounded-lg border border-rose-500/50 bg-rose-500/12 p-3 text-xs text-rose-700 dark:text-rose-200 space-y-1"
              >
                <div className="flex items-center gap-1.5 font-semibold">
                  <AlertTriangle className="h-4 w-4 text-rose-500" />
                  Pre-Commit Secret / Large-File Warnings
                </div>
                <ul className="list-disc pl-5">
                  {commitPreview.safety_warnings.map((w, idx) => (
                    <li key={idx} className="font-mono-code">{w}</li>
                  ))}
                </ul>
              </div>
            )}
            <div className="rounded-lg bg-[var(--bg-elevated)] p-3 text-xs space-y-1">
              <div>
                <span className="text-[var(--text-muted)]">Message:</span>{" "}
                <span className="font-medium">{commitPreview.message}</span>
              </div>
              <div className="font-mono-code text-[11px]">
                Paths: {commitPreview.paths.join(", ")}
              </div>
              {commitPreview.untracked_paths && (
                <div className="font-mono-code text-[11px] text-amber-500">
                  Untracked: {commitPreview.untracked_paths}
                </div>
              )}
            </div>
            <UnifiedDiffViewer
              diff={commitPreview.tracked_diff}
              emptyLabel="No tracked diff (selected paths may be new untracked files)."
            />
          </div>
        )}
      </ConfirmMutationModal>

      {/* Pull Confirmation Modal */}
      <ConfirmMutationModal
        open={Boolean(pullPreview)}
        title="Confirm Git Pull"
        warning="This updates your local working tree from the remote repository."
        confirmLabel="Execute Git Pull"
        expiresAt={pullPreview?.expires_at}
        isSubmitting={executePull.isPending}
        error={executePull.error}
        onClose={() => setPullPreview(null)}
        onConfirm={() => {
          if (pullPreview) executePull.mutate(pullPreview.preview_token);
        }}
      >
        {pullPreview && (
          <div className="font-mono-code rounded-lg bg-[var(--bg-canvas)] p-3 text-xs">
            $ {pullPreview.command}
          </div>
        )}
      </ConfirmMutationModal>

      {/* Push Confirmation Modal */}
      <ConfirmMutationModal
        open={Boolean(pushPreview)}
        title={`Confirm Non-Force Push (${pushPreview?.remote}/${pushPreview?.branch})`}
        warning={pushPreview?.warning || "No force push is ever performed."}
        confirmLabel="Execute Push"
        expiresAt={pushPreview?.expires_at}
        isSubmitting={executePush.isPending}
        error={executePush.error}
        onClose={() => setPushPreview(null)}
        onConfirm={() => {
          if (pushPreview) executePush.mutate(pushPreview.preview_token);
        }}
      >
        {pushPreview && (
          <div className="space-y-3 text-xs">
            <div className="rounded-lg bg-[var(--bg-elevated)] p-3 space-y-1">
              <div className="font-semibold">Branch Protection Check (Best-Effort)</div>
              <pre className="font-mono-code text-[11px] text-[var(--text-secondary)]">
                {JSON.stringify(pushPreview.branch_protection, null, 2)}
              </pre>
            </div>
            <div className="rounded-lg bg-[var(--bg-canvas)] p-3">
              <div className="font-mono-code mb-1 text-[11px] text-[var(--text-muted)]">
                git push --dry-run output
              </div>
              <pre className="font-mono-code whitespace-pre-wrap text-[11px]">
                {pushPreview.dry_run_output || "(no output)"}
              </pre>
            </div>
          </div>
        )}
      </ConfirmMutationModal>
      {/* Branch, Remote & Stash Confirmation Modals */}
      <ConfirmMutationModal
        open={Boolean(branchPreview)}
        title={`Confirm Branch Checkout (${branchPreview?.branch || ""})`}
        warning={branchPreview?.warning || ""}
        confirmLabel="Switch Branch"
        expiresAt={branchPreview?.expires_at}
        isSubmitting={execBranch.isPending}
        error={execBranch.error}
        onClose={() => setBranchPreview(null)}
        onConfirm={() => branchPreview && execBranch.mutate(branchPreview.preview_token)}
      >
        <div className="font-mono-code rounded-lg bg-[var(--bg-canvas)] p-3 text-xs">
          $ {branchPreview?.command}
        </div>
      </ConfirmMutationModal>

      <ConfirmMutationModal
        open={Boolean(remotePreview)}
        title={`Confirm Remote (${remotePreview?.name || ""})`}
        warning={remotePreview?.warning || ""}
        confirmLabel="Save Remote"
        expiresAt={remotePreview?.expires_at}
        isSubmitting={execRemote.isPending}
        error={execRemote.error}
        onClose={() => setRemotePreview(null)}
        onConfirm={() => remotePreview && execRemote.mutate(remotePreview.preview_token)}
      >
        <div className="font-mono-code rounded-lg bg-[var(--bg-canvas)] p-3 text-xs">
          $ {remotePreview?.command}
        </div>
      </ConfirmMutationModal>

      <ConfirmMutationModal
        open={Boolean(stashPreview)}
        title={`Confirm Safe Stash (${stashPreview?.action || ""})`}
        warning={stashPreview?.warning || ""}
        confirmLabel={`Run git stash ${stashPreview?.action || ""}`}
        expiresAt={stashPreview?.expires_at}
        isSubmitting={execStash.isPending}
        error={execStash.error}
        onClose={() => setStashPreview(null)}
        onConfirm={() => stashPreview && execStash.mutate(stashPreview.preview_token)}
      >
        <div className="font-mono-code rounded-lg bg-[var(--bg-canvas)] p-3 text-xs">
          $ {stashPreview?.command}
        </div>
      </ConfirmMutationModal>
    </div>
  );
}
