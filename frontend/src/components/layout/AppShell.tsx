import React, { useEffect, useState } from "react";
import { NavLink } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  Camera,
  Command,
  FileCode2,
  GitBranch,
  LayoutDashboard,
  Moon,
  Rocket,
  Settings,
  Sun,
  Terminal,
} from "lucide-react";
import { apiRequest, bootstrapSession } from "../../api/client";
import type { AuthStatusResult } from "../../api/types";
import { useConsole } from "../../context/ConsoleContext";
import { StatusBadge } from "../common/StatusBadge";
import { SettingsDrawer } from "../settings/SettingsDrawer";
import { CommandPalette } from "./CommandPalette";
import { RepoQuickSwitcher } from "./RepoQuickSwitcher";

const NAV_ITEMS = [
  { to: "/", label: "Overview", icon: LayoutDashboard },
  { to: "/profile", label: "Profile & README", icon: FileCode2 },
  { to: "/github-ops", label: "GitHub Ops", icon: Rocket },
  { to: "/git", label: "Safe Git Workbench", icon: GitBranch },
  { to: "/screenshots", label: "Playwright Studio", icon: Camera },
  { to: "/audit", label: "Activity & Audit", icon: Activity },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const { theme, toggleTheme, setSettingsOpen } = useConsole();
  const [paletteOpen, setPaletteOpen] = useState(false);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPaletteOpen((prev) => !prev);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const { data: session } = useQuery({
    queryKey: ["session-bootstrap"],
    queryFn: () => bootstrapSession(),
  });

  const { data: auth } = useQuery({
    queryKey: ["github-auth"],
    queryFn: () => apiRequest<AuthStatusResult>("/github/auth"),
    enabled: Boolean(session?.config.token_status.configured),
    retry: false,
  });

  const remaining = auth?.rate_limit?.remaining;
  const limit = auth?.rate_limit?.limit;

  return (
    <div className="flex h-screen overflow-hidden bg-[var(--bg-canvas)] text-[var(--text-primary)]">
      {/* Sidebar */}
      <aside className="flex w-64 shrink-0 flex-col border-r border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-4">
        <div className="flex items-center gap-2.5 px-2 pb-4">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-cyan-500/35 bg-cyan-500/12 text-cyan-500 dark:text-cyan-300">
            <Terminal className="h-4 w-4" />
          </div>
          <div>
            <div className="font-mono-code text-xs font-bold tracking-wider">GITHUB BRIDGE</div>
            <div className="font-mono-code text-[10px] text-[var(--text-muted)]">
              TELEMETRY CONSOLE v{session?.version || "0.2.0"}
            </div>
          </div>
        </div>

        <nav className="space-y-1" aria-label="Main workspaces">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              className={({ isActive }) =>
                `flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm font-medium transition ${
                  isActive
                    ? "bg-cyan-500/15 text-cyan-600 dark:text-cyan-300"
                    : "text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
                }`
              }
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="mt-4 flex-1 overflow-y-auto">
          <RepoQuickSwitcher />
        </div>

        <div className="mt-3 flex items-center justify-between gap-2 border-t border-[var(--border-subtle)] pt-3">
          <button
            type="button"
            onClick={() => setSettingsOpen(true)}
            className="flex flex-1 items-center gap-2 rounded-lg border border-[var(--border-subtle)] px-2.5 py-1.5 text-xs font-medium text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
          >
            <Settings className="h-3.5 w-3.5" />
            Settings
          </button>
          <button
            type="button"
            onClick={toggleTheme}
            aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
            className="rounded-lg border border-[var(--border-subtle)] p-1.5 text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
          >
            {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          </button>
        </div>
      </aside>

      {/* Main viewport */}
      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
        <header className="flex h-13 shrink-0 items-center justify-between border-b border-[var(--border-subtle)] bg-[var(--bg-surface)]/80 px-6 backdrop-blur-xs">
          <div className="flex items-center gap-2.5">
            <span className="h-2 w-2 rounded-full bg-emerald-400" />
            <span className="font-mono-code text-xs text-[var(--text-secondary)]">
              LOCAL LOOPBACK • 127.0.0.1
            </span>
          </div>

          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={() => setPaletteOpen(true)}
              className="font-mono-code inline-flex items-center gap-1.5 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2 py-1 text-[11px] text-[var(--text-secondary)] hover:border-cyan-500/40 hover:text-[var(--text-primary)]"
              title="Open Command Palette (Ctrl+K)"
            >
              <Command className="h-3 w-3" />
              <span>Ctrl+K</span>
            </button>
            {auth?.login ? (
              <StatusBadge variant="emerald">@{auth.login}</StatusBadge>
            ) : (
              <button type="button" onClick={() => setSettingsOpen(true)}>
                <StatusBadge variant="amber">
                  {session?.config.token_status.configured ? "auth check needed" : "no GITHUB_TOKEN"}
                </StatusBadge>
              </button>
            )}
            {remaining !== undefined && limit !== undefined && (
              <StatusBadge variant={remaining < 100 ? "amber" : "cyan"}>
                API {remaining}/{limit}
              </StatusBadge>
            )}
            <StatusBadge variant="neutral">
              roots: {session?.config.allowed_repo_roots.length ?? 0}
            </StatusBadge>
          </div>
        </header>

        <main className="flex-1 overflow-y-auto p-6">
          <div className="mx-auto max-w-6xl">{children}</div>
        </main>
      </div>

      <SettingsDrawer />
      <CommandPalette open={paletteOpen} onClose={() => setPaletteOpen(false)} />
    </div>
  );
}
