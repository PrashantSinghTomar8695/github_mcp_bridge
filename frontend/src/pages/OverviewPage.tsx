import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  CheckCircle2,
  ExternalLink,
  RefreshCw,
  Search,
  Shield,
  UserCheck,
} from "lucide-react";
import { apiRequest, bootstrapSession } from "../api/client";
import type {
  AuditListResponse,
  AuthStatusResult,
  HealthResponse,
  RepoValidationResult,
} from "../api/types";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { StatusBadge } from "../components/common/StatusBadge";
import { useConsole } from "../context/ConsoleContext";

export function OverviewPage() {
  const { setSettingsOpen } = useConsole();
  const queryClient = useQueryClient();
  const [repoInput, setRepoInput] = useState("");

  const { data: session } = useQuery({
    queryKey: ["session-bootstrap"],
    queryFn: () => bootstrapSession(),
  });

  const { data: health } = useQuery({
    queryKey: ["health"],
    queryFn: () => apiRequest<HealthResponse>("/health"),
  });

  const authQuery = useQuery({
    queryKey: ["github-auth"],
    queryFn: () => apiRequest<AuthStatusResult>("/github/auth"),
    enabled: Boolean(session?.config.token_status.configured),
    retry: false,
  });

  const auditQuery = useQuery({
    queryKey: ["audit-events", "recent"],
    queryFn: () => apiRequest<AuditListResponse>("/audit?limit=8"),
  });

  const validateRepo = useMutation({
    mutationFn: (repository?: string) =>
      apiRequest<RepoValidationResult>("/github/repositories/validate", {
        method: "POST",
        body: { repository: repository?.trim() || undefined },
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["audit-events"] }),
  });

  const rate = authQuery.data?.rate_limit;
  const ratePercent =
    rate?.limit && rate.remaining !== undefined
      ? Math.round((rate.remaining / rate.limit) * 100)
      : 0;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">System Overview & Repository Validator</h1>
          <p className="text-sm text-[var(--text-secondary)]">
            Inspect authenticated GitHub identity, rate limits, runtime health, and repository permissions.
          </p>
        </div>
        <button
          type="button"
          onClick={() => authQuery.refetch()}
          className="inline-flex items-center gap-2 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-2 text-xs font-medium text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${authQuery.isFetching ? "animate-spin" : ""}`} />
          Refresh Auth Status
        </button>
      </div>

      {/* Status Cards */}
      <div className="grid gap-4 md:grid-cols-3">
        {/* Identity */}
        <div className="telemetry-panel space-y-3 p-4">
          <div className="flex items-center justify-between">
            <span className="font-mono-code text-xs uppercase tracking-wider text-[var(--text-muted)]">
              GitHub Identity
            </span>
            <UserCheck className="h-4 w-4 text-cyan-400" />
          </div>
          {!session?.config.token_status.configured ? (
            <div className="space-y-2">
              <p className="text-sm text-[var(--text-secondary)]">No GITHUB_TOKEN configured.</p>
              <button
                type="button"
                onClick={() => setSettingsOpen(true)}
                className="rounded-md bg-cyan-500/15 px-3 py-1.5 text-xs font-medium text-cyan-500 hover:bg-cyan-500/25"
              >
                Configure in Settings
              </button>
            </div>
          ) : authQuery.isLoading ? (
            <div className="text-xs text-[var(--text-muted)]">Checking /user...</div>
          ) : authQuery.error ? (
            <ErrorAlert error={authQuery.error} title="Auth check failed" />
          ) : authQuery.data ? (
            <div className="space-y-2">
              <div className="flex items-center gap-2">
                <span className="text-base font-semibold">@{authQuery.data.login}</span>
                <StatusBadge variant="emerald">authenticated</StatusBadge>
              </div>
              {authQuery.data.name && (
                <div className="text-xs text-[var(--text-secondary)]">{authQuery.data.name}</div>
              )}
              {authQuery.data.profile_url && (
                <a
                  href={authQuery.data.profile_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 text-xs text-cyan-500 hover:underline"
                >
                  {authQuery.data.profile_url}
                  <ExternalLink className="h-3 w-3" />
                </a>
              )}
              <p className="text-[11px] text-[var(--text-muted)]">{authQuery.data.permissions_note}</p>
            </div>
          ) : null}
        </div>

        {/* Rate Limits */}
        <div className="telemetry-panel space-y-3 p-4">
          <div className="flex items-center justify-between">
            <span className="font-mono-code text-xs uppercase tracking-wider text-[var(--text-muted)]">
              GitHub Rate Limit
            </span>
            <Shield className="h-4 w-4 text-emerald-400" />
          </div>
          {rate && rate.limit ? (
            <div className="space-y-2.5">
              <div className="font-mono-code text-2xl font-bold">
                {rate.remaining}{" "}
                <span className="text-xs font-normal text-[var(--text-muted)]">/ {rate.limit}</span>
              </div>
              <div className="h-2 w-full overflow-hidden rounded-full bg-[var(--bg-elevated)]">
                <div
                  className="h-full rounded-full bg-cyan-400 transition-all"
                  style={{ width: `${ratePercent}%` }}
                />
              </div>
              <div className="font-mono-code text-[11px] text-[var(--text-muted)]">
                used: {rate.used ?? 0} • reset:{" "}
                {rate.reset ? new Date(rate.reset * 1000).toLocaleTimeString() : "n/a"}
              </div>
            </div>
          ) : (
            <p className="text-xs text-[var(--text-muted)]">
              Authenticate with a GitHub token to view live API quota telemetry.
            </p>
          )}
        </div>

        {/* Local Runtime Health */}
        <div className="telemetry-panel space-y-3 p-4">
          <div className="flex items-center justify-between">
            <span className="font-mono-code text-xs uppercase tracking-wider text-[var(--text-muted)]">
              Local Runtime Health
            </span>
            <CheckCircle2 className="h-4 w-4 text-cyan-400" />
          </div>
          <div className="space-y-2 text-xs">
            <div className="flex items-center justify-between">
              <span className="text-[var(--text-secondary)]">SQLite Store</span>
              <StatusBadge variant={health?.sqlite_ready ? "emerald" : "amber"}>
                {health?.sqlite_ready ? "ready" : "initializing"}
              </StatusBadge>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-[var(--text-secondary)]">Playwright Chromium</span>
              <StatusBadge variant={health?.playwright_chromium_installed ? "emerald" : "amber"}>
                {health?.playwright_chromium_installed ? "installed" : "missing"}
              </StatusBadge>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-[var(--text-secondary)]">Token Source</span>
              <StatusBadge variant={session?.config.token_status.configured ? "cyan" : "amber"}>
                {session?.config.token_status.source || "none"}
              </StatusBadge>
            </div>
          </div>
        </div>
      </div>

      {/* Repository Validator */}
      <section className="telemetry-panel space-y-4 p-5">
        <div>
          <h2 className="text-base font-semibold">Validate GitHub Repository Access</h2>
          <p className="text-xs text-[var(--text-secondary)]">
            Equivalent to <code className="font-mono-code">github_validate_repository</code>. Leave blank to check{" "}
            <code className="font-mono-code">{session?.config.github_default_repo || "GITHUB_DEFAULT_REPO"}</code>.
          </p>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            validateRepo.mutate(repoInput);
          }}
          className="flex flex-wrap gap-2.5"
        >
          <input
            type="text"
            value={repoInput}
            onChange={(e) => setRepoInput(e.target.value)}
            placeholder={session?.config.github_default_repo || "owner/repository"}
            className="telemetry-input font-mono-code min-w-64 flex-1 px-3 py-2 text-sm"
          />
          <button
            type="submit"
            disabled={validateRepo.isPending}
            className="inline-flex items-center gap-2 rounded-lg bg-cyan-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
          >
            <Search className="h-4 w-4" />
            {validateRepo.isPending ? "Validating..." : "Validate Repository"}
          </button>
        </form>

        {validateRepo.error && <ErrorAlert error={validateRepo.error} title="Repository validation failed" />}

        {validateRepo.data && (
          <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <a
                href={validateRepo.data.url || "#"}
                target="_blank"
                rel="noreferrer"
                className="font-mono-code inline-flex items-center gap-1.5 text-sm font-semibold text-cyan-500 hover:underline"
              >
                {validateRepo.data.repository}
                <ExternalLink className="h-3.5 w-3.5" />
              </a>
              <div className="flex flex-wrap gap-1.5">
                <StatusBadge variant={validateRepo.data.private ? "amber" : "emerald"}>
                  {validateRepo.data.private ? "private" : "public"}
                </StatusBadge>
                {validateRepo.data.default_branch && (
                  <StatusBadge variant="cyan">default: {validateRepo.data.default_branch}</StatusBadge>
                )}
                {validateRepo.data.archived && <StatusBadge variant="rose">archived</StatusBadge>}
              </div>
            </div>
            <div className="flex flex-wrap gap-2">
              {Object.entries(validateRepo.data.permissions || {}).map(([perm, allowed]) => (
                <StatusBadge key={perm} variant={allowed ? "emerald" : "neutral"}>
                  {perm}: {allowed ? "yes" : "no"}
                </StatusBadge>
              ))}
            </div>
          </div>
        )}
      </section>

      {/* Recent Audit Events */}
      <section className="telemetry-panel space-y-3 p-5">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold">Recent Console Activity</h2>
          <span className="font-mono-code text-xs text-[var(--text-muted)]">
            {auditQuery.data?.total ?? 0} total events
          </span>
        </div>
        {auditQuery.data?.items.length ? (
          <div className="divide-y divide-[var(--border-subtle)]">
            {auditQuery.data.items.map((ev) => (
              <div key={ev.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5 text-xs">
                <div className="flex items-center gap-2">
                  <StatusBadge
                    variant={ev.status === "success" ? "emerald" : ev.status === "blocked" ? "amber" : "rose"}
                  >
                    {ev.phase}
                  </StatusBadge>
                  <span className="font-mono-code font-medium text-[var(--text-primary)]">{ev.action}</span>
                  <span className="text-[var(--text-secondary)]">{ev.summary}</span>
                </div>
                <span className="font-mono-code text-[11px] text-[var(--text-muted)]">
                  {new Date(ev.timestamp).toLocaleTimeString()}
                </span>
              </div>
            ))}
          </div>
        ) : (
          <p className="text-xs text-[var(--text-muted)]">No activity recorded yet.</p>
        )}
      </section>
    </div>
  );
}
