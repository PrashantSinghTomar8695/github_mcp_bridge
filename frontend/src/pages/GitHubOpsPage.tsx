import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ExternalLink,
  FileUp,
  FolderPlus,
  GitPullRequest,
  Play,
  RefreshCw,
  Rocket,
  Tag,
} from "lucide-react";
import { apiRequest, bootstrapSession } from "../api/client";
import type {
  PullRequestPreview,
  PullRequestResult,
  PullRequestSummary,
  ReleaseDraftNotes,
  ReleasePreview,
  ReleaseResult,
  ReleaseSummary,
  RepoCreatePreview,
  RepoCreateResult,
  RepoFilePreview,
  RepoFileWriteResult,
  RepoMetaPreview,
  RepoMetaResult,
  RerunWorkflowPreview,
  WorkflowRunSummary,
} from "../api/types";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { StatusBadge } from "../components/common/StatusBadge";
import { UnifiedDiffViewer } from "../components/diff/UnifiedDiffViewer";
import { ConfirmMutationModal } from "../components/safety/ConfirmMutationModal";

type OpsTab = "repos" | "prs" | "releases";

export function GitHubOpsPage() {
  const queryClient = useQueryClient();
  const [tab, setTab] = useState<OpsTab>("repos");
  const { data: session } = useQuery({
    queryKey: ["session-bootstrap"],
    queryFn: () => bootstrapSession(),
  });
  const [targetRepo, setTargetRepo] = useState("");
  const activeRepo = targetRepo.trim() || session?.config.github_default_repo || "";

  // ---- #3 Create Repo / Meta / File ----
  const [newRepoName, setNewRepoName] = useState("");
  const [newRepoDesc, setNewRepoDesc] = useState("");
  const [newRepoPrivate, setNewRepoPrivate] = useState(true);
  const [newRepoInit, setNewRepoInit] = useState(false);
  const [createPreview, setCreatePreview] = useState<RepoCreatePreview | null>(null);
  const [createResult, setCreateResult] = useState<RepoCreateResult | null>(null);

  const [metaDesc, setMetaDesc] = useState("");
  const [metaTopics, setMetaTopics] = useState("");
  const [metaPreview, setMetaPreview] = useState<RepoMetaPreview | null>(null);
  const [metaResult, setMetaResult] = useState<RepoMetaResult | null>(null);

  const [filePath, setFilePath] = useState("assets/banner.svg");
  const [fileBranch, setFileBranch] = useState("");
  const [fileMsg, setFileMsg] = useState("feat: add repository file");
  const [fileContent, setFileContent] = useState("");
  const [filePreview, setFilePreview] = useState<RepoFilePreview | null>(null);
  const [fileResult, setFileResult] = useState<RepoFileWriteResult | null>(null);

  const previewCreate = useMutation({
    mutationFn: () =>
      apiRequest<RepoCreatePreview>("/github/repositories/create/preview", {
        method: "POST",
        body: { name: newRepoName, description: newRepoDesc, private: newRepoPrivate, auto_init: newRepoInit },
      }),
    onSuccess: (res) => {
      setCreateResult(null);
      setCreatePreview(res);
    },
  });
  const execCreate = useMutation({
    mutationFn: (token: string) =>
      apiRequest<RepoCreateResult>("/github/repositories/create/execute", {
        method: "POST",
        body: { preview_token: token, confirm: true },
      }),
    onSuccess: (res) => {
      setCreatePreview(null);
      setCreateResult(res);
      setTargetRepo(res.repository);
      queryClient.invalidateQueries({ queryKey: ["audit-events"] });
    },
  });

  const previewMeta = useMutation({
    mutationFn: () =>
      apiRequest<RepoMetaPreview>("/github/repositories/meta/preview", {
        method: "POST",
        body: {
          repository: activeRepo || undefined,
          description: metaDesc.trim() ? metaDesc : undefined,
          topics: metaTopics.trim()
            ? metaTopics.split(",").map((t) => t.trim()).filter(Boolean)
            : undefined,
        },
      }),
    onSuccess: (res) => {
      setMetaResult(null);
      setMetaPreview(res);
    },
  });
  const execMeta = useMutation({
    mutationFn: (token: string) =>
      apiRequest<RepoMetaResult>("/github/repositories/meta/execute", {
        method: "POST",
        body: { preview_token: token, confirm: true },
      }),
    onSuccess: (res) => {
      setMetaPreview(null);
      setMetaResult(res);
      queryClient.invalidateQueries({ queryKey: ["audit-events"] });
    },
  });

  const previewFile = useMutation({
    mutationFn: () =>
      apiRequest<RepoFilePreview>("/github/repositories/file/preview", {
        method: "POST",
        body: {
          repository: activeRepo || undefined,
          path: filePath,
          new_content: fileContent,
          message: fileMsg,
          branch: fileBranch.trim() || undefined,
        },
      }),
    onSuccess: (res) => {
      setFileResult(null);
      setFilePreview(res);
    },
  });
  const execFile = useMutation({
    mutationFn: (token: string) =>
      apiRequest<RepoFileWriteResult>("/github/repositories/file/execute", {
        method: "POST",
        body: { preview_token: token, confirm: true },
      }),
    onSuccess: (res) => {
      setFilePreview(null);
      setFileResult(res);
      queryClient.invalidateQueries({ queryKey: ["audit-events"] });
    },
  });

  // ---- #10 PRs & CI Runs ----
  const prsQuery = useQuery({
    queryKey: ["github-prs", activeRepo],
    queryFn: () =>
      apiRequest<PullRequestSummary[]>(`/github/pulls?repository=${encodeURIComponent(activeRepo)}`),
    enabled: tab === "prs" && Boolean(activeRepo) && Boolean(session?.config.token_status.configured),
    retry: false,
  });
  const runsQuery = useQuery({
    queryKey: ["github-runs", activeRepo],
    queryFn: () =>
      apiRequest<WorkflowRunSummary[]>(`/github/actions/runs?repository=${encodeURIComponent(activeRepo)}`),
    enabled: tab === "prs" && Boolean(activeRepo) && Boolean(session?.config.token_status.configured),
    retry: false,
  });

  const [prTitle, setPrTitle] = useState("");
  const [prHead, setPrHead] = useState("");
  const [prBase, setPrBase] = useState("");
  const [prBody, setPrBody] = useState("");
  const [prDraft, setPrDraft] = useState(false);
  const [prPreview, setPrPreview] = useState<PullRequestPreview | null>(null);
  const [prResult, setPrResult] = useState<PullRequestResult | null>(null);
  const [rerunPreview, setRerunPreview] = useState<RerunWorkflowPreview | null>(null);

  const previewPr = useMutation({
    mutationFn: () =>
      apiRequest<PullRequestPreview>("/github/pulls/preview", {
        method: "POST",
        body: {
          repository: activeRepo || undefined,
          title: prTitle,
          head: prHead,
          base: prBase.trim() || undefined,
          body: prBody,
          draft: prDraft,
        },
      }),
    onSuccess: (res) => {
      setPrResult(null);
      setPrPreview(res);
    },
  });
  const execPr = useMutation({
    mutationFn: (token: string) =>
      apiRequest<PullRequestResult>("/github/pulls/execute", {
        method: "POST",
        body: { preview_token: token, confirm: true },
      }),
    onSuccess: (res) => {
      setPrPreview(null);
      setPrResult(res);
      setPrTitle("");
      setPrBody("");
      prsQuery.refetch();
      queryClient.invalidateQueries({ queryKey: ["audit-events"] });
    },
  });

  const previewRerun = useMutation({
    mutationFn: (runId: number) =>
      apiRequest<RerunWorkflowPreview>("/github/actions/rerun/preview", {
        method: "POST",
        body: { repository: activeRepo || undefined, run_id: runId },
      }),
    onSuccess: (res) => setRerunPreview(res),
  });
  const execRerun = useMutation({
    mutationFn: (token: string) =>
      apiRequest("/github/actions/rerun/execute", {
        method: "POST",
        body: { preview_token: token, confirm: true },
      }),
    onSuccess: () => {
      setRerunPreview(null);
      runsQuery.refetch();
      queryClient.invalidateQueries({ queryKey: ["audit-events"] });
    },
  });

  // ---- #13 Releases ----
  const releasesQuery = useQuery({
    queryKey: ["github-releases", activeRepo],
    queryFn: () =>
      apiRequest<ReleaseSummary[]>(`/github/releases?repository=${encodeURIComponent(activeRepo)}`),
    enabled: tab === "releases" && Boolean(activeRepo) && Boolean(session?.config.token_status.configured),
    retry: false,
  });

  const [relTag, setRelTag] = useState("v0.2.0");
  const [relName, setRelName] = useState("");
  const [relTarget, setRelTarget] = useState("");
  const [relBody, setRelBody] = useState("");
  const [relDraft, setRelDraft] = useState(false);
  const [relPre, setRelPre] = useState(false);
  const [relPreview, setRelPreview] = useState<ReleasePreview | null>(null);
  const [relResult, setRelResult] = useState<ReleaseResult | null>(null);

  const draftNotes = useMutation({
    mutationFn: () =>
      apiRequest<ReleaseDraftNotes>(
        `/github/releases/draft-notes?repository=${encodeURIComponent(activeRepo)}`,
      ),
    onSuccess: (res) => setRelBody(res.suggested_notes),
  });
  const previewRelease = useMutation({
    mutationFn: () =>
      apiRequest<ReleasePreview>("/github/releases/preview", {
        method: "POST",
        body: {
          repository: activeRepo || undefined,
          tag_name: relTag,
          name: relName.trim() || undefined,
          body: relBody,
          target_commitish: relTarget.trim() || undefined,
          draft: relDraft,
          prerelease: relPre,
        },
      }),
    onSuccess: (res) => {
      setRelResult(null);
      setRelPreview(res);
    },
  });
  const execRelease = useMutation({
    mutationFn: (token: string) =>
      apiRequest<ReleaseResult>("/github/releases/execute", {
        method: "POST",
        body: { preview_token: token, confirm: true },
      }),
    onSuccess: (res) => {
      setRelPreview(null);
      setRelResult(res);
      releasesQuery.refetch();
      queryClient.invalidateQueries({ queryKey: ["audit-events"] });
    },
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">GitHub Ops</h1>
          <p className="text-sm text-[var(--text-secondary)]">
            Create repos, update topics/files, open PRs, monitor CI Actions, and publish tagged releases—all preview-first.
          </p>
        </div>
        <div className="inline-flex rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-1">
          {(
            [
              ["repos", "Repos & Files"],
              ["prs", "PRs & CI Actions"],
              ["releases", "Tags & Releases"],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              onClick={() => setTab(id)}
              className={`rounded-md px-3 py-1.5 text-xs font-medium transition ${
                tab === id
                  ? "bg-cyan-500/20 text-cyan-600 dark:text-cyan-300"
                  : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {/* Target repo bar */}
      <div className="telemetry-panel flex flex-wrap items-center gap-3 p-4">
        <span className="font-mono-code text-xs uppercase text-[var(--text-muted)]">Target Repo</span>
        <input
          type="text"
          value={targetRepo}
          onChange={(e) => setTargetRepo(e.target.value)}
          placeholder={session?.config.github_default_repo || "owner/repository"}
          className="telemetry-input font-mono-code min-w-64 flex-1 px-3 py-1.5 text-xs"
        />
        {activeRepo && <StatusBadge variant="cyan">{activeRepo}</StatusBadge>}
      </div>

      {tab === "repos" && (
        <div className="space-y-5">
          <div className="grid gap-4 lg:grid-cols-2">
            {/* Create Repo */}
            <section className="telemetry-panel space-y-3 p-5">
              <h2 className="flex items-center gap-2 text-sm font-semibold">
                <FolderPlus className="h-4 w-4 text-cyan-400" />
                Create Repository
              </h2>
              <input
                type="text"
                value={newRepoName}
                onChange={(e) => setNewRepoName(e.target.value)}
                placeholder="new-repo-name"
                className="telemetry-input font-mono-code w-full px-3 py-2 text-xs"
              />
              <input
                type="text"
                value={newRepoDesc}
                onChange={(e) => setNewRepoDesc(e.target.value)}
                placeholder="Short repository description"
                className="telemetry-input w-full px-3 py-2 text-xs"
              />
              <div className="flex flex-wrap gap-4 text-xs text-[var(--text-secondary)]">
                <label className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={newRepoPrivate}
                    onChange={(e) => setNewRepoPrivate(e.target.checked)}
                    className="accent-cyan-500"
                  />
                  Private repository
                </label>
                <label className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={newRepoInit}
                    onChange={(e) => setNewRepoInit(e.target.checked)}
                    className="accent-cyan-500"
                  />
                  Initialize with README
                </label>
              </div>
              {previewCreate.error && <ErrorAlert error={previewCreate.error} />}
              {createResult && (
                <div className="rounded-lg border border-emerald-500/35 bg-emerald-500/10 p-3 text-xs text-emerald-700 dark:text-emerald-200">
                  Created{" "}
                  <a href={createResult.url || "#"} target="_blank" rel="noreferrer" className="underline">
                    {createResult.repository}
                  </a>
                </div>
              )}
              <button
                type="button"
                disabled={!newRepoName.trim() || previewCreate.isPending}
                onClick={() => previewCreate.mutate()}
                className="rounded-lg bg-cyan-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-45"
              >
                Preview Create Repo
              </button>
            </section>

            {/* Update Description & Topics */}
            <section className="telemetry-panel space-y-3 p-5">
              <h2 className="flex items-center gap-2 text-sm font-semibold">
                <Tag className="h-4 w-4 text-emerald-400" />
                Update Description & Topics
              </h2>
              <input
                type="text"
                value={metaDesc}
                onChange={(e) => setMetaDesc(e.target.value)}
                placeholder="Repository About description (optional)"
                className="telemetry-input w-full px-3 py-2 text-xs"
              />
              <input
                type="text"
                value={metaTopics}
                onChange={(e) => setMetaTopics(e.target.value)}
                placeholder="Topics comma-separated (e.g. mcp, fastapi, react, playwright)"
                className="telemetry-input font-mono-code w-full px-3 py-2 text-xs"
              />
              {previewMeta.error && <ErrorAlert error={previewMeta.error} />}
              {metaResult && (
                <div className="rounded-lg border border-emerald-500/35 bg-emerald-500/10 p-3 text-xs text-emerald-700 dark:text-emerald-200">
                  Updated {metaResult.repository} — topics: {metaResult.topics.join(", ") || "(none)"}
                </div>
              )}
              <button
                type="button"
                disabled={!activeRepo || (!metaDesc.trim() && !metaTopics.trim()) || previewMeta.isPending}
                onClick={() => previewMeta.mutate()}
                className="rounded-lg border border-emerald-500/35 bg-emerald-500/12 px-4 py-2 text-xs font-semibold text-emerald-700 hover:bg-emerald-500/20 dark:text-emerald-300 disabled:opacity-45"
              >
                Preview Metadata Update
              </button>
            </section>
          </div>

          {/* Commit Arbitrary File */}
          <section className="telemetry-panel space-y-3 p-5">
            <h2 className="flex items-center gap-2 text-sm font-semibold">
              <FileUp className="h-4 w-4 text-cyan-400" />
              Commit File to Repository (e.g. `assets/banner.svg`)
            </h2>
            <div className="grid gap-3 md:grid-cols-3">
              <input
                type="text"
                value={filePath}
                onChange={(e) => setFilePath(e.target.value)}
                placeholder="assets/banner.svg"
                className="telemetry-input font-mono-code px-3 py-2 text-xs"
              />
              <input
                type="text"
                value={fileMsg}
                onChange={(e) => setFileMsg(e.target.value)}
                placeholder="Commit message"
                className="telemetry-input px-3 py-2 text-xs"
              />
              <input
                type="text"
                value={fileBranch}
                onChange={(e) => setFileBranch(e.target.value)}
                placeholder="Branch (optional)"
                className="telemetry-input font-mono-code px-3 py-2 text-xs"
              />
            </div>
            <textarea
              rows={8}
              value={fileContent}
              onChange={(e) => setFileContent(e.target.value)}
              placeholder="Paste SVG, Markdown, JSON, or text file contents..."
              className="telemetry-input font-mono-code w-full p-3 text-xs"
            />
            {previewFile.error && <ErrorAlert error={previewFile.error} />}
            {fileResult && (
              <div className="rounded-lg border border-emerald-500/35 bg-emerald-500/10 p-3 text-xs text-emerald-700 dark:text-emerald-200">
                Committed <span className="font-mono-code">{fileResult.path}</span>{" "}
                {fileResult.commit_url && (
                  <a href={fileResult.commit_url} target="_blank" rel="noreferrer" className="underline">
                    View commit
                  </a>
                )}
              </div>
            )}
            <button
              type="button"
              disabled={!activeRepo || !filePath.trim() || !fileContent || previewFile.isPending}
              onClick={() => previewFile.mutate()}
              className="rounded-lg bg-cyan-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-45"
            >
              Preview File Diff & Commit
            </button>
          </section>
        </div>
      )}

      {tab === "prs" && (
        <div className="grid gap-4 lg:grid-cols-2">
          {/* Pull Requests */}
          <section className="telemetry-panel space-y-4 p-5">
            <div className="flex items-center justify-between">
              <h2 className="flex items-center gap-2 text-sm font-semibold">
                <GitPullRequest className="h-4 w-4 text-cyan-400" />
                Open Pull Requests
              </h2>
              <button
                type="button"
                onClick={() => prsQuery.refetch()}
                className="rounded p-1 text-[var(--text-muted)] hover:bg-[var(--bg-elevated)]"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${prsQuery.isFetching ? "animate-spin" : ""}`} />
              </button>
            </div>
            {prsQuery.error && <ErrorAlert error={prsQuery.error} />}
            <div className="space-y-2">
              {prsQuery.data?.length ? (
                prsQuery.data.map((pr) => (
                  <a
                    key={pr.number}
                    href={pr.html_url}
                    target="_blank"
                    rel="noreferrer"
                    className="flex items-center justify-between gap-2 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-2.5 text-xs hover:border-cyan-500/40"
                  >
                    <div className="min-w-0">
                      <div className="truncate font-medium">
                        #{pr.number} {pr.title}
                      </div>
                      <div className="font-mono-code text-[11px] text-[var(--text-muted)]">
                        {pr.head} → {pr.base}
                      </div>
                    </div>
                    <ExternalLink className="h-3.5 w-3.5 shrink-0 text-cyan-400" />
                  </a>
                ))
              ) : (
                <p className="text-xs text-[var(--text-muted)]">No open pull requests found.</p>
              )}
            </div>

            <div className="space-y-2.5 border-t border-[var(--border-subtle)] pt-4">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-[var(--text-secondary)]">
                Open New Pull Request
              </h3>
              <input
                type="text"
                value={prTitle}
                onChange={(e) => setPrTitle(e.target.value)}
                placeholder="PR title"
                className="telemetry-input w-full px-3 py-2 text-xs"
              />
              <div className="grid grid-cols-2 gap-2">
                <input
                  type="text"
                  value={prHead}
                  onChange={(e) => setPrHead(e.target.value)}
                  placeholder="head branch (e.g. feat/x)"
                  className="telemetry-input font-mono-code px-3 py-2 text-xs"
                />
                <input
                  type="text"
                  value={prBase}
                  onChange={(e) => setPrBase(e.target.value)}
                  placeholder="base branch (default)"
                  className="telemetry-input font-mono-code px-3 py-2 text-xs"
                />
              </div>
              <textarea
                rows={3}
                value={prBody}
                onChange={(e) => setPrBody(e.target.value)}
                placeholder="PR description (optional)"
                className="telemetry-input w-full px-3 py-2 text-xs"
              />
              <label className="flex items-center gap-2 text-xs text-[var(--text-secondary)]">
                <input
                  type="checkbox"
                  checked={prDraft}
                  onChange={(e) => setPrDraft(e.target.checked)}
                  className="accent-cyan-500"
                />
                Open as Draft PR
              </label>
              {previewPr.error && <ErrorAlert error={previewPr.error} />}
              {prResult && (
                <div className="rounded-lg border border-emerald-500/35 bg-emerald-500/10 p-3 text-xs text-emerald-700 dark:text-emerald-200">
                  Opened{" "}
                  <a href={prResult.html_url} target="_blank" rel="noreferrer" className="underline">
                    PR #{prResult.number}
                  </a>
                </div>
              )}
              <button
                type="button"
                disabled={!activeRepo || !prTitle.trim() || !prHead.trim() || previewPr.isPending}
                onClick={() => previewPr.mutate()}
                className="rounded-lg bg-cyan-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-45"
              >
                Preview Create PR
              </button>
            </div>
          </section>

          {/* CI Actions */}
          <section className="telemetry-panel space-y-4 p-5">
            <div className="flex items-center justify-between">
              <h2 className="flex items-center gap-2 text-sm font-semibold">
                <Play className="h-4 w-4 text-emerald-400" />
                GitHub Actions CI Runs
              </h2>
              <button
                type="button"
                onClick={() => runsQuery.refetch()}
                className="rounded p-1 text-[var(--text-muted)] hover:bg-[var(--bg-elevated)]"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${runsQuery.isFetching ? "animate-spin" : ""}`} />
              </button>
            </div>
            {runsQuery.error && <ErrorAlert error={runsQuery.error} />}
            <div className="space-y-2">
              {runsQuery.data?.length ? (
                runsQuery.data.map((run) => {
                  const failed = run.conclusion === "failure";
                  const variant =
                    run.conclusion === "success"
                      ? "emerald"
                      : failed
                        ? "rose"
                        : "amber";
                  return (
                    <div
                      key={run.id}
                      className="flex items-center justify-between gap-2 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-2.5 text-xs"
                    >
                      <div className="min-w-0">
                        <a
                          href={run.html_url}
                          target="_blank"
                          rel="noreferrer"
                          className="truncate font-medium hover:text-cyan-400"
                        >
                          {run.name}
                        </a>
                        <div className="font-mono-code text-[11px] text-[var(--text-muted)]">
                          {run.head_branch} • {run.head_sha?.slice(0, 7)}
                        </div>
                      </div>
                      <div className="flex items-center gap-1.5">
                        <StatusBadge variant={variant}>{run.conclusion || run.status}</StatusBadge>
                        {failed && (
                          <button
                            type="button"
                            onClick={() => previewRerun.mutate(run.id)}
                            className="rounded border border-amber-500/40 px-2 py-0.5 text-[11px] text-amber-400 hover:bg-amber-500/10"
                          >
                            Re-run
                          </button>
                        )}
                      </div>
                    </div>
                  );
                })
              ) : (
                <p className="text-xs text-[var(--text-muted)]">No workflow runs recorded.</p>
              )}
            </div>
          </section>
        </div>
      )}

      {tab === "releases" && (
        <div className="grid gap-4 lg:grid-cols-2">
          <section className="telemetry-panel space-y-3 p-5">
            <div className="flex items-center justify-between">
              <h2 className="flex items-center gap-2 text-sm font-semibold">
                <Rocket className="h-4 w-4 text-cyan-400" />
                Publish Tagged Release
              </h2>
              <button
                type="button"
                disabled={!activeRepo || draftNotes.isPending}
                onClick={() => draftNotes.mutate()}
                className="rounded-lg border border-cyan-500/35 px-2.5 py-1 text-xs text-cyan-500 hover:bg-cyan-500/10 disabled:opacity-45"
              >
                {draftNotes.isPending ? "Drafting..." : "Draft Notes from Commits"}
              </button>
            </div>
            <div className="grid grid-cols-3 gap-2">
              <input
                type="text"
                value={relTag}
                onChange={(e) => setRelTag(e.target.value)}
                placeholder="v0.2.0"
                className="telemetry-input font-mono-code px-3 py-2 text-xs"
              />
              <input
                type="text"
                value={relName}
                onChange={(e) => setRelName(e.target.value)}
                placeholder="Release title (optional)"
                className="telemetry-input px-3 py-2 text-xs"
              />
              <input
                type="text"
                value={relTarget}
                onChange={(e) => setRelTarget(e.target.value)}
                placeholder="Target branch/SHA"
                className="telemetry-input font-mono-code px-3 py-2 text-xs"
              />
            </div>
            <textarea
              rows={8}
              value={relBody}
              onChange={(e) => setRelBody(e.target.value)}
              placeholder="Release notes Markdown..."
              className="telemetry-input font-mono-code w-full p-3 text-xs"
            />
            <div className="flex gap-4 text-xs text-[var(--text-secondary)]">
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={relDraft}
                  onChange={(e) => setRelDraft(e.target.checked)}
                  className="accent-cyan-500"
                />
                Draft
              </label>
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={relPre}
                  onChange={(e) => setRelPre(e.target.checked)}
                  className="accent-cyan-500"
                />
                Pre-release
              </label>
            </div>
            {draftNotes.error && <ErrorAlert error={draftNotes.error} />}
            {previewRelease.error && <ErrorAlert error={previewRelease.error} />}
            {relResult && (
              <div className="rounded-lg border border-emerald-500/35 bg-emerald-500/10 p-3 text-xs text-emerald-700 dark:text-emerald-200">
                Published{" "}
                <a href={relResult.html_url} target="_blank" rel="noreferrer" className="underline">
                  {relResult.tag_name}
                </a>
              </div>
            )}
            <button
              type="button"
              disabled={!activeRepo || !relTag.trim() || previewRelease.isPending}
              onClick={() => previewRelease.mutate()}
              className="rounded-lg bg-cyan-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-45"
            >
              Preview Release
            </button>
          </section>

          <section className="telemetry-panel space-y-3 p-5">
            <h2 className="text-sm font-semibold">Recent Releases</h2>
            {releasesQuery.error && <ErrorAlert error={releasesQuery.error} />}
            <div className="space-y-2">
              {releasesQuery.data?.length ? (
                releasesQuery.data.map((r) => (
                  <a
                    key={r.id}
                    href={r.html_url}
                    target="_blank"
                    rel="noreferrer"
                    className="flex items-center justify-between gap-2 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-3 text-xs hover:border-cyan-500/40"
                  >
                    <div>
                      <div className="font-mono-code font-semibold text-cyan-400">{r.tag_name}</div>
                      <div className="text-[var(--text-secondary)]">{r.name || r.tag_name}</div>
                    </div>
                    <div className="flex gap-1.5">
                      {r.draft && <StatusBadge variant="amber">draft</StatusBadge>}
                      {r.prerelease && <StatusBadge variant="neutral">pre</StatusBadge>}
                      <ExternalLink className="h-3.5 w-3.5 text-[var(--text-muted)]" />
                    </div>
                  </a>
                ))
              ) : (
                <p className="text-xs text-[var(--text-muted)]">No releases published yet.</p>
              )}
            </div>
          </section>
        </div>
      )}

      {/* Modals */}
      <ConfirmMutationModal
        open={Boolean(createPreview)}
        title={`Confirm Create Repository (${createPreview?.name || ""})`}
        warning={createPreview?.warning || ""}
        confirmLabel="Create Repository"
        expiresAt={createPreview?.expires_at}
        isSubmitting={execCreate.isPending}
        error={execCreate.error}
        onClose={() => setCreatePreview(null)}
        onConfirm={() => createPreview && execCreate.mutate(createPreview.preview_token)}
      >
        {createPreview && (
          <div className="font-mono-code rounded-lg bg-[var(--bg-elevated)] p-3 text-xs space-y-1">
            <div>name: {createPreview.name}</div>
            <div>visibility: {createPreview.private ? "private" : "PUBLIC"}</div>
            <div>description: {createPreview.description || "(none)"}</div>
            <div>auto_init: {String(createPreview.auto_init)}</div>
          </div>
        )}
      </ConfirmMutationModal>

      <ConfirmMutationModal
        open={Boolean(metaPreview)}
        title={`Confirm Metadata Update (${metaPreview?.repository || ""})`}
        warning={metaPreview?.warning || ""}
        confirmLabel="Apply Metadata"
        expiresAt={metaPreview?.expires_at}
        isSubmitting={execMeta.isPending}
        error={execMeta.error}
        onClose={() => setMetaPreview(null)}
        onConfirm={() => metaPreview && execMeta.mutate(metaPreview.preview_token)}
      >
        {metaPreview && (
          <div className="font-mono-code rounded-lg bg-[var(--bg-elevated)] p-3 text-xs space-y-1">
            {metaPreview.new_description !== null && (
              <div>description: {metaPreview.new_description}</div>
            )}
            {metaPreview.new_topics !== null && (
              <div>topics: {metaPreview.new_topics?.join(", ") || "(empty)"}</div>
            )}
          </div>
        )}
      </ConfirmMutationModal>

      <ConfirmMutationModal
        open={Boolean(filePreview)}
        title={`Confirm File Commit (${filePreview?.repository}/${filePreview?.path})`}
        warning={filePreview?.warning || ""}
        confirmLabel="Commit File"
        expiresAt={filePreview?.expires_at}
        isSubmitting={execFile.isPending}
        error={execFile.error}
        onClose={() => setFilePreview(null)}
        onConfirm={() => filePreview && execFile.mutate(filePreview.preview_token)}
      >
        {filePreview && <UnifiedDiffViewer diff={filePreview.diff} />}
      </ConfirmMutationModal>

      <ConfirmMutationModal
        open={Boolean(prPreview)}
        title={`Confirm Pull Request (${prPreview?.repository || ""})`}
        warning={prPreview?.warning || ""}
        confirmLabel="Open Pull Request"
        expiresAt={prPreview?.expires_at}
        isSubmitting={execPr.isPending}
        error={execPr.error}
        onClose={() => setPrPreview(null)}
        onConfirm={() => prPreview && execPr.mutate(prPreview.preview_token)}
      >
        {prPreview && (
          <div className="font-mono-code rounded-lg bg-[var(--bg-elevated)] p-3 text-xs space-y-1">
            <div>title: {prPreview.title}</div>
            <div>
              branch: {prPreview.head} → {prPreview.base}
            </div>
            <div>draft: {String(prPreview.draft)}</div>
          </div>
        )}
      </ConfirmMutationModal>

      <ConfirmMutationModal
        open={Boolean(rerunPreview)}
        title={`Confirm Re-run Failed Jobs (#${rerunPreview?.run_id || ""})`}
        warning={rerunPreview?.warning || ""}
        confirmLabel="Re-run Failed Jobs"
        expiresAt={rerunPreview?.expires_at}
        isSubmitting={execRerun.isPending}
        error={execRerun.error}
        onClose={() => setRerunPreview(null)}
        onConfirm={() => rerunPreview && execRerun.mutate(rerunPreview.preview_token)}
      >
        <div className="font-mono-code text-xs text-[var(--text-secondary)]">
          Repository: {rerunPreview?.repository} • Run ID: {rerunPreview?.run_id}
        </div>
      </ConfirmMutationModal>

      <ConfirmMutationModal
        open={Boolean(relPreview)}
        title={`Confirm GitHub Release (${relPreview?.tag_name || ""})`}
        warning={relPreview?.warning || ""}
        confirmLabel="Publish Release"
        expiresAt={relPreview?.expires_at}
        isSubmitting={execRelease.isPending}
        error={execRelease.error}
        onClose={() => setRelPreview(null)}
        onConfirm={() => relPreview && execRelease.mutate(relPreview.preview_token)}
      >
        {relPreview && (
          <div className="space-y-2 text-xs">
            <div className="font-mono-code">
              {relPreview.repository} • tag: {relPreview.tag_name} ({relPreview.name})
            </div>
            <pre className="font-mono-code max-h-48 overflow-auto rounded-lg bg-[var(--bg-canvas)] p-3 whitespace-pre-wrap">
              {relPreview.body || "(empty release notes)"}
            </pre>
          </div>
        )}
      </ConfirmMutationModal>
    </div>
  );
}
