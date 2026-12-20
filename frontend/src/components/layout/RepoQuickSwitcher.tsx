import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FolderGit2, RefreshCw, Star } from "lucide-react";
import { apiRequest } from "../../api/client";
import type { DiscoveredRepo } from "../../api/types";
import { useConsole } from "../../context/ConsoleContext";

export function RepoQuickSwitcher() {
  const { selectedRepoPath, setSelectedRepoPath, setSettingsOpen } = useConsole();
  const queryClient = useQueryClient();

  const { data: repos = [], isFetching, refetch } = useQuery({
    queryKey: ["discovered-repos"],
    queryFn: () => apiRequest<DiscoveredRepo[]>("/git/repos/discover"),
  });

  const addFav = useMutation({
    mutationFn: (repo: DiscoveredRepo) =>
      apiRequest("/git/repos/favorites", {
        method: "POST",
        body: { path: repo.path, label: repo.name },
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["discovered-repos"] }),
  });

  const removeFav = useMutation({
    mutationFn: (favId: number) =>
      apiRequest(`/git/repos/favorites/${favId}`, { method: "DELETE" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["discovered-repos"] }),
  });

  return (
    <div className="space-y-2 border-t border-[var(--border-subtle)] pt-3">
      <div className="flex items-center justify-between px-2">
        <span className="font-mono-code text-[10px] font-semibold uppercase tracking-widest text-[var(--text-muted)]">
          Local Repos
        </span>
        <button
          type="button"
          onClick={() => refetch()}
          title="Rescan ALLOWED_REPO_ROOTS"
          className="rounded p-1 text-[var(--text-muted)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
        >
          <RefreshCw className={`h-3 w-3 ${isFetching ? "animate-spin" : ""}`} />
        </button>
      </div>

      {repos.length === 0 ? (
        <div className="px-2 text-[11px] text-[var(--text-muted)]">
          <p>No repos discovered.</p>
          <button
            type="button"
            onClick={() => setSettingsOpen(true)}
            className="mt-1 text-cyan-500 hover:underline"
          >
            Configure ALLOWED_REPO_ROOTS
          </button>
        </div>
      ) : (
        <div className="max-h-56 space-y-1 overflow-y-auto pr-1">
          {repos.map((repo) => {
            const active = selectedRepoPath === repo.path;
            return (
              <div
                key={repo.path}
                className={`group flex items-center justify-between gap-1 rounded-md px-2 py-1.5 text-xs transition ${
                  active
                    ? "bg-cyan-500/15 text-cyan-600 dark:text-cyan-300"
                    : "text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)]"
                }`}
              >
                <button
                  type="button"
                  onClick={() => setSelectedRepoPath(repo.path)}
                  className="flex min-w-0 flex-1 items-center gap-2 text-left"
                  title={repo.path}
                >
                  <FolderGit2 className="h-3.5 w-3.5 shrink-0 opacity-75" />
                  <div className="min-w-0 flex-1">
                    <div className="truncate font-medium">{repo.label || repo.name}</div>
                    <div className="font-mono-code flex items-center gap-1.5 text-[10px] text-[var(--text-muted)]">
                      <span className="truncate">{repo.branch}</span>
                      <span
                        className={`h-1.5 w-1.5 shrink-0 rounded-full ${
                          repo.clean ? "bg-emerald-400" : "bg-amber-400"
                        }`}
                      />
                    </div>
                  </div>
                </button>
                <button
                  type="button"
                  aria-label={repo.is_favorite ? "Remove favorite" : "Pin favorite"}
                  onClick={() => {
                    if (repo.is_favorite && repo.favorite_id) {
                      removeFav.mutate(repo.favorite_id);
                    } else {
                      addFav.mutate(repo);
                    }
                  }}
                  className="rounded p-1 opacity-60 hover:opacity-100"
                >
                  <Star
                    className={`h-3 w-3 ${
                      repo.is_favorite ? "fill-amber-400 text-amber-400" : "text-[var(--text-muted)]"
                    }`}
                  />
                </button>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
