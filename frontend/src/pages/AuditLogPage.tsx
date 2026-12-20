import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { RefreshCw, Search } from "lucide-react";
import { apiRequest } from "../api/client";
import type { AuditListResponse } from "../api/types";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { StatusBadge } from "../components/common/StatusBadge";

export function AuditLogPage() {
  const [category, setCategory] = useState("");
  const [phase, setPhase] = useState("");
  const [search, setSearch] = useState("");

  const query = useQuery({
    queryKey: ["audit-events", category, phase, search],
    queryFn: () => {
      const qs = new URLSearchParams({ limit: "100" });
      if (category) qs.set("category", category);
      if (phase) qs.set("phase", phase);
      if (search.trim()) qs.set("search", search.trim());
      return apiRequest<AuditListResponse>(`/audit?${qs.toString()}`);
    },
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Activity & Audit Log</h1>
          <p className="text-sm text-[var(--text-secondary)]">
            Local SQLite trail of every previewed and executed GitHub, Git, settings, and Playwright action.
          </p>
        </div>
        <button
          type="button"
          onClick={() => query.refetch()}
          className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-2 text-xs font-medium text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)]"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${query.isFetching ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </div>

      {/* Filters */}
      <div className="telemetry-panel flex flex-wrap items-center gap-3 p-4">
        <div className="relative min-w-56 flex-1">
          <Search className="pointer-events-none absolute top-2.5 left-3 h-3.5 w-3.5 text-[var(--text-muted)]" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search action, target, summary, or SHA..."
            className="telemetry-input w-full py-2 pr-3 pl-8 text-xs"
          />
        </div>
        <select
          value={category}
          onChange={(e) => setCategory(e.target.value)}
          className="telemetry-input px-3 py-2 text-xs"
        >
          <option value="">All Categories</option>
          <option value="github">github</option>
          <option value="profile">profile</option>
          <option value="git">git</option>
          <option value="screenshot">screenshot</option>
          <option value="settings">settings</option>
        </select>
        <select
          value={phase}
          onChange={(e) => setPhase(e.target.value)}
          className="telemetry-input px-3 py-2 text-xs"
        >
          <option value="">All Phases</option>
          <option value="preview">preview</option>
          <option value="execute">execute</option>
          <option value="read">read</option>
        </select>
      </div>

      {query.error && <ErrorAlert error={query.error} title="Failed to load audit log" />}

      <section className="telemetry-panel overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-[var(--border-subtle)] bg-[var(--bg-elevated)] font-mono-code text-[11px] uppercase text-[var(--text-muted)]">
              <tr>
                <th className="px-4 py-2.5">Timestamp</th>
                <th className="px-4 py-2.5">Category / Action</th>
                <th className="px-4 py-2.5">Phase</th>
                <th className="px-4 py-2.5">Status</th>
                <th className="px-4 py-2.5">Summary & Target</th>
                <th className="px-4 py-2.5">SHA</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border-subtle)]">
              {query.data?.items.length ? (
                query.data.items.map((ev) => (
                  <tr key={ev.id} className="hover:bg-[var(--bg-elevated)]/40">
                    <td className="font-mono-code whitespace-nowrap px-4 py-3 text-[11px] text-[var(--text-muted)]">
                      {new Date(ev.timestamp).toLocaleString()}
                    </td>
                    <td className="px-4 py-3">
                      <div className="font-mono-code font-semibold text-[var(--text-primary)]">
                        {ev.action}
                      </div>
                      <div className="font-mono-code text-[10px] text-[var(--text-muted)]">
                        {ev.category}
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge variant={ev.phase === "execute" ? "cyan" : "neutral"}>
                        {ev.phase}
                      </StatusBadge>
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge
                        variant={
                          ev.status === "success" ? "emerald" : ev.status === "blocked" ? "amber" : "rose"
                        }
                      >
                        {ev.status}
                      </StatusBadge>
                    </td>
                    <td className="max-w-md px-4 py-3">
                      <div className="text-[var(--text-primary)]">{ev.summary}</div>
                      <div className="font-mono-code truncate text-[11px] text-[var(--text-muted)]">
                        {ev.target}
                      </div>
                    </td>
                    <td className="font-mono-code whitespace-nowrap px-4 py-3 text-[11px] text-cyan-500">
                      {ev.commit_sha ? ev.commit_sha.slice(0, 8) : "—"}
                    </td>
                  </tr>
                ))
              ) : (
                <tr>
                  <td colSpan={6} className="px-4 py-8 text-center text-[var(--text-muted)]">
                    No matching audit events.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
