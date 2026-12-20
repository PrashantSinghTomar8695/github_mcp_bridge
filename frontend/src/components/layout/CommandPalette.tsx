import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  Camera,
  FileCode2,
  FolderGit2,
  GitBranch,
  LayoutDashboard,
  Moon,
  Rocket,
  Search,
  Settings,
  Sun,
} from "lucide-react";
import { apiRequest } from "../../api/client";
import type { DiscoveredRepo } from "../../api/types";
import { useConsole } from "../../context/ConsoleContext";

interface CommandItem {
  id: string;
  label: string;
  subtitle: string;
  group: "Workspace" | "Local Repo" | "Action";
  icon: React.ComponentType<{ className?: string }>;
  run: () => void;
}

export function CommandPalette({ open, onClose }: { open: boolean; onClose: () => void }) {
  const navigate = useNavigate();
  const { theme, toggleTheme, setSettingsOpen, setSelectedRepoPath } = useConsole();
  const [query, setQuery] = useState("");
  const [activeIdx, setActiveIdx] = useState(0);

  const { data: repos = [] } = useQuery({
    queryKey: ["discovered-repos"],
    queryFn: () => apiRequest<DiscoveredRepo[]>("/git/repos/discover"),
    enabled: open,
  });

  useEffect(() => {
    if (open) {
      setQuery("");
      setActiveIdx(0);
    }
  }, [open]);

  const items = useMemo<CommandItem[]>(() => {
    const base: CommandItem[] = [
      { id: "nav-overview", label: "Go to Overview", subtitle: "Auth, rate limits, repo validator", group: "Workspace", icon: LayoutDashboard, run: () => navigate("/") },
      { id: "nav-profile", label: "Go to Profile & README Studio", subtitle: "Markdown preview, SVG banner builder, presets", group: "Workspace", icon: FileCode2, run: () => navigate("/profile") },
      { id: "nav-ops", label: "Go to GitHub Ops", subtitle: "Create repo, topics, PRs, CI Actions, releases", group: "Workspace", icon: Rocket, run: () => navigate("/github-ops") },
      { id: "nav-git", label: "Go to Safe Git Workbench", subtitle: "Explicit staging, branches, remotes, stash, log", group: "Workspace", icon: GitBranch, run: () => navigate("/git") },
      { id: "nav-shots", label: "Go to Playwright Studio", subtitle: "Single capture, matrix capture, visual diff slider", group: "Workspace", icon: Camera, run: () => navigate("/screenshots") },
      { id: "nav-audit", label: "Go to Activity & Audit Log", subtitle: "Search local SQLite audit history", group: "Workspace", icon: Activity, run: () => navigate("/audit") },
      { id: "act-settings", label: "Open Runtime Settings", subtitle: "PAT, .env persistence, roots, mcp.json", group: "Action", icon: Settings, run: () => setSettingsOpen(true) },
      { id: "act-theme", label: `Switch to ${theme === "dark" ? "Light" : "Dark"} Theme`, subtitle: "Toggle Telemetry Console appearance", group: "Action", icon: theme === "dark" ? Sun : Moon, run: toggleTheme },
    ];
    const repoItems: CommandItem[] = repos.map((r) => ({
      id: `repo-${r.path}`,
      label: r.label || r.name,
      subtitle: `${r.branch} • ${r.path}`,
      group: "Local Repo",
      icon: FolderGit2,
      run: () => {
        setSelectedRepoPath(r.path);
        navigate("/git");
      },
    }));
    const all = [...base, ...repoItems];
    const term = query.trim().toLowerCase();
    if (!term) return all;
    return all.filter(
      (item) =>
        item.label.toLowerCase().includes(term) ||
        item.subtitle.toLowerCase().includes(term) ||
        item.group.toLowerCase().includes(term),
    );
  }, [navigate, query, repos, setSelectedRepoPath, setSettingsOpen, theme, toggleTheme]);

  if (!open) return null;

  const runItem = (item: CommandItem) => {
    onClose();
    item.run();
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center bg-black/65 px-4 pt-24 backdrop-blur-xs"
      role="dialog"
      aria-modal="true"
      aria-label="Command Palette"
      onClick={onClose}
    >
      <div
        className="telemetry-panel w-full max-w-xl overflow-hidden shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-2.5 border-b border-[var(--border-subtle)] px-4 py-3">
          <Search className="h-4 w-4 text-cyan-400" />
          <input
            autoFocus
            type="text"
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setActiveIdx(0);
            }}
            onKeyDown={(e) => {
              if (e.key === "Escape") onClose();
              else if (e.key === "ArrowDown") {
                e.preventDefault();
                setActiveIdx((i) => Math.min(i + 1, Math.max(0, items.length - 1)));
              } else if (e.key === "ArrowUp") {
                e.preventDefault();
                setActiveIdx((i) => Math.max(i - 1, 0));
              } else if (e.key === "Enter" && items[activeIdx]) {
                e.preventDefault();
                runItem(items[activeIdx]);
              }
            }}
            placeholder="Jump to workspace, local repo, or action..."
            className="w-full bg-transparent text-sm text-[var(--text-primary)] outline-none placeholder:text-[var(--text-muted)]"
          />
          <kbd className="font-mono-code rounded border border-[var(--border-subtle)] px-1.5 py-0.5 text-[10px] text-[var(--text-muted)]">
            ESC
          </kbd>
        </div>

        <div className="max-h-80 overflow-y-auto p-2">
          {items.length === 0 ? (
            <div className="p-6 text-center text-xs text-[var(--text-muted)]">No matching commands.</div>
          ) : (
            items.map((item, idx) => {
              const Icon = item.icon;
              return (
                <button
                  key={item.id}
                  type="button"
                  onMouseEnter={() => setActiveIdx(idx)}
                  onClick={() => runItem(item)}
                  className={`flex w-full items-center justify-between gap-3 rounded-lg px-3 py-2 text-left text-xs transition ${
                    idx === activeIdx
                      ? "bg-cyan-500/15 text-cyan-600 dark:text-cyan-300"
                      : "text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)]"
                  }`}
                >
                  <div className="flex min-w-0 items-center gap-2.5">
                    <Icon className="h-4 w-4 shrink-0 opacity-80" />
                    <div className="min-w-0">
                      <div className="truncate font-medium text-[var(--text-primary)]">{item.label}</div>
                      <div className="font-mono-code truncate text-[10.5px] text-[var(--text-muted)]">
                        {item.subtitle}
                      </div>
                    </div>
                  </div>
                  <span className="font-mono-code shrink-0 text-[10px] uppercase text-[var(--text-muted)]">
                    {item.group}
                  </span>
                </button>
              );
            })
          )}
        </div>
      </div>
    </div>
  );
}
