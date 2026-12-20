import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import DOMPurify from "dompurify";
import { marked } from "marked";
import {
  Download,
  Eye,
  FolderSearch,
  Image as ImageIcon,
  Plus,
  Sparkles,
  Trash2,
  UserPen,
} from "lucide-react";
import { apiRequest, bootstrapSession } from "../api/client";
import type {
  AuthStatusResult,
  ContextSynthesisResult,
  CurrentProfileFields,
  FuturisticProfileResult,
  ProfileUpdatePreview,
  ProfileUpdateResult,
  ReadmeCurrentResult,
  ReadmePreviewResult,
  ReadmeWriteResult,
  RepoFilePreview,
  RepoFileWriteResult,
} from "../api/types";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { StatusBadge } from "../components/common/StatusBadge";
import { UnifiedDiffViewer } from "../components/diff/UnifiedDiffViewer";
import { ConfirmMutationModal } from "../components/safety/ConfirmMutationModal";
import { useConsole } from "../context/ConsoleContext";

type Tab = "readme" | "banner" | "metadata";
type EditorView = "edit" | "split" | "preview";
type PresetStyle = "Telemetry HUD" | "Cyber-Minimal" | "Monochrome Glass";

interface ProjectRow {
  name: string;
  url: string;
  description: string;
}

export function ProfileStudioPage() {
  const { selectedRepoPath } = useConsole();
  const queryClient = useQueryClient();
  const [tab, setTab] = useState<Tab>("readme");

  const { data: session } = useQuery({
    queryKey: ["session-bootstrap"],
    queryFn: () => bootstrapSession(),
  });

  const authQuery = useQuery({
    queryKey: ["github-auth"],
    queryFn: () => apiRequest<AuthStatusResult>("/github/auth"),
    enabled: Boolean(session?.config.token_status.configured),
    retry: false,
  });

  // ---- Profile Metadata state ----
  const [bio, setBio] = useState("");
  const [name, setName] = useState("");
  const [location, setLocation] = useState("");
  const [blog, setBlog] = useState("");
  const [company, setCompany] = useState("");
  const [dirtyFields, setDirtyFields] = useState<Record<string, boolean>>({});
  const [profilePreview, setProfilePreview] = useState<ProfileUpdatePreview | null>(null);
  const [profileResult, setProfileResult] = useState<ProfileUpdateResult | null>(null);

  const loadCurrentProfile = useMutation({
    mutationFn: () => apiRequest<CurrentProfileFields>("/github/profile"),
    onSuccess: (data) => {
      setBio(data.bio || "");
      setName(data.name || "");
      setLocation(data.location || "");
      setBlog(data.blog || "");
      setCompany(data.company || "");
      setDirtyFields({});
    },
  });

  const previewProfileMutation = useMutation({
    mutationFn: () => {
      const values = { bio, name, location, blog, company };
      const body: Record<string, string> = {};
      for (const [k, v] of Object.entries(values)) {
        if (dirtyFields[k]) body[k] = v;
      }
      return apiRequest<ProfileUpdatePreview>("/github/profile/preview", {
        method: "POST",
        body,
      });
    },
    onSuccess: (data) => {
      setProfileResult(null);
      setProfilePreview(data);
    },
  });

  const executeProfileMutation = useMutation({
    mutationFn: (previewToken: string) =>
      apiRequest<ProfileUpdateResult>("/github/profile/execute", {
        method: "POST",
        body: { preview_token: previewToken, confirm: true },
      }),
    onSuccess: (res) => {
      setProfilePreview(null);
      setProfileResult(res);
      queryClient.invalidateQueries({ queryKey: ["github-auth"] });
      queryClient.invalidateQueries({ queryKey: ["audit-events"] });
    },
  });

  // ---- README Studio state ----
  const [username, setUsername] = useState("");
  const [branch, setBranch] = useState("");
  const [commitMessage, setCommitMessage] = useState("Update profile README");
  const [readmeContent, setReadmeContent] = useState("");
  const [editorView, setEditorView] = useState<EditorView>("split");
  const [style, setStyle] = useState<PresetStyle>("Telemetry HUD");
  const [headline, setHeadline] = useState("Systems • Automation • Developer Tooling");
  const [stackText, setStackText] = useState("Linux, Python, Bash, Git, CI/CD");
  const [projects, setProjects] = useState<ProjectRow[]>([]);
  const [workspacePath, setWorkspacePath] = useState(selectedRepoPath);
  const [preserveBlocks, setPreserveBlocks] = useState(true);
  const [synthesisInfo, setSynthesisInfo] = useState<ContextSynthesisResult | null>(null);
  const [readmePreview, setReadmePreview] = useState<ReadmePreviewResult | null>(null);
  const [readmeResult, setReadmeResult] = useState<ReadmeWriteResult | null>(null);

  // ---- #8 SVG Banner Builder state ----
  const [bannerDisplayName, setBannerDisplayName] = useState("");
  const [bannerSubtitle, setBannerSubtitle] = useState("SYSTEMS & EDGE COMPUTE  •  LOCAL-FIRST  •  FULL-STACK");
  const [bannerPills, setBannerPills] = useState("PYTHON · TS, FASTAPI · REACT, MCP · GIT, PLAYWRIGHT");
  const [bannerAccent, setBannerAccent] = useState("#22D3EE");
  const [bannerSecondary, setBannerSecondary] = useState("#6366F1");
  const [bannerStatus, setBannerStatus] = useState("SYSTEMS ONLINE");
  const [bannerAnimated, setBannerAnimated] = useState(true);
  const [bannerSvg, setBannerSvg] = useState("");
  const [bannerPublishPreview, setBannerPublishPreview] = useState<RepoFilePreview | null>(null);
  const [bannerPublishResult, setBannerPublishResult] = useState<RepoFileWriteResult | null>(null);

  const sanitizedPreviewHtml = useMemo(() => {
    if (!readmeContent.trim() || editorView === "edit") return "";
    const rawHtml = marked.parse(readmeContent, { async: false }) as string;
    return DOMPurify.sanitize(rawHtml);
  }, [readmeContent, editorView]);

  const renderBanner = useMutation({
    mutationFn: () =>
      apiRequest<{ svg: string }>("/profile/banner/render", {
        method: "POST",
        body: {
          username: username.trim() || "operator",
          display_name: bannerDisplayName.trim() || username.trim() || "DEVELOPER",
          subtitle: bannerSubtitle,
          pills: bannerPills.split(",").map((p) => p.trim()).filter(Boolean),
          accent: bannerAccent,
          secondary: bannerSecondary,
          status_text: bannerStatus,
          animated: bannerAnimated,
        },
      }),
    onSuccess: (res) => setBannerSvg(res.svg),
  });

  const previewPublishBanner = useMutation({
    mutationFn: () =>
      apiRequest<RepoFilePreview>("/github/repositories/file/preview", {
        method: "POST",
        body: {
          repository: `${username.trim()}/${username.trim()}`,
          path: "assets/banner.svg",
          new_content: bannerSvg,
          message: "feat: update Telemetry HUD banner SVG",
        },
      }),
    onSuccess: (res) => {
      setBannerPublishResult(null);
      setBannerPublishPreview(res);
    },
  });

  const execPublishBanner = useMutation({
    mutationFn: (token: string) =>
      apiRequest<RepoFileWriteResult>("/github/repositories/file/execute", {
        method: "POST",
        body: { preview_token: token, confirm: true },
      }),
    onSuccess: (res) => {
      setBannerPublishPreview(null);
      setBannerPublishResult(res);
      queryClient.invalidateQueries({ queryKey: ["audit-events"] });
    },
  });

  useEffect(() => {
    if (authQuery.data?.login && !username) {
      setUsername(authQuery.data.login);
    }
  }, [authQuery.data?.login, username]);

  useEffect(() => {
    if (selectedRepoPath && !workspacePath) {
      setWorkspacePath(selectedRepoPath);
    }
  }, [selectedRepoPath, workspacePath]);

  const loadRemoteReadme = useMutation({
    mutationFn: () => {
      const qs = new URLSearchParams({ username: username.trim() });
      if (branch.trim()) qs.set("branch", branch.trim());
      return apiRequest<ReadmeCurrentResult>(`/profile/readme?${qs.toString()}`);
    },
    onSuccess: (res) => {
      setReadmeContent(res.content);
    },
  });

  const generatePreset = useMutation({
    mutationFn: () =>
      apiRequest<FuturisticProfileResult>("/profile/readme/generate", {
        method: "POST",
        body: {
          username: username.trim(),
          style,
          headline,
          stack: stackText
            .split(",")
            .map((s) => s.trim())
            .filter(Boolean),
          projects: projects.filter((p) => p.name.trim()),
        },
      }),
    onSuccess: (res) => {
      setReadmeContent(res.content);
    },
  });

  const synthesizeWorkspace = useMutation({
    mutationFn: () =>
      apiRequest<ContextSynthesisResult>("/profile/readme/synthesize", {
        method: "POST",
        body: {
          workspace_path: workspacePath.trim(),
          username: username.trim(),
          preserve_marked_blocks: preserveBlocks,
        },
      }),
    onSuccess: (res) => {
      setSynthesisInfo(res);
      setReadmeContent(res.suggested_readme);
      queryClient.invalidateQueries({ queryKey: ["audit-events"] });
    },
  });

  const previewReadmeMutation = useMutation({
    mutationFn: () =>
      apiRequest<ReadmePreviewResult>("/profile/readme/preview", {
        method: "POST",
        body: {
          username: username.trim(),
          new_content: readmeContent,
          message: commitMessage.trim() || "Update profile README",
          branch: branch.trim() || undefined,
        },
      }),
    onSuccess: (res) => {
      setReadmeResult(null);
      setReadmePreview(res);
    },
  });

  const executeReadmeMutation = useMutation({
    mutationFn: (previewToken: string) =>
      apiRequest<ReadmeWriteResult>("/profile/readme/execute", {
        method: "POST",
        body: { preview_token: previewToken, confirm: true },
      }),
    onSuccess: (res) => {
      setReadmePreview(null);
      setReadmeResult(res);
      queryClient.invalidateQueries({ queryKey: ["audit-events"] });
    },
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Profile & README Studio</h1>
          <p className="text-sm text-[var(--text-secondary)]">
            Generate GitHub-safe presets, scan local workspace signals (LLM-free), preview diffs, and publish safely.
          </p>
        </div>

        <div className="inline-flex rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-1">
          <button
            type="button"
            onClick={() => setTab("readme")}
            className={`rounded-md px-3 py-1.5 text-xs font-medium transition ${
              tab === "readme"
                ? "bg-cyan-500/20 text-cyan-600 dark:text-cyan-300"
                : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
            }`}
          >
            Profile README Studio
          </button>
          <button
            type="button"
            onClick={() => setTab("banner")}
            className={`rounded-md px-3 py-1.5 text-xs font-medium transition ${
              tab === "banner"
                ? "bg-cyan-500/20 text-cyan-600 dark:text-cyan-300"
                : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
            }`}
          >
            SVG Banner Builder
          </button>
          <button
            type="button"
            onClick={() => setTab("metadata")}
            className={`rounded-md px-3 py-1.5 text-xs font-medium transition ${
              tab === "metadata"
                ? "bg-cyan-500/20 text-cyan-600 dark:text-cyan-300"
                : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
            }`}
          >
            Profile Metadata
          </button>
        </div>
      </div>

      {tab === "banner" ? (
        <section className="telemetry-panel space-y-4 p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="flex items-center gap-2 text-base font-semibold">
                <ImageIcon className="h-4 w-4 text-cyan-400" />
                Telemetry HUD SVG Banner Builder
              </h2>
              <p className="text-xs text-[var(--text-secondary)]">
                Generate a GitHub-safe animated SVG hero banner and publish it directly to{" "}
                <code className="font-mono-code">{username || "username"}/{username || "username"}/assets/banner.svg</code>.
              </p>
            </div>
            <button
              type="button"
              onClick={() => renderBanner.mutate()}
              disabled={renderBanner.isPending}
              className="rounded-lg bg-cyan-500 px-3.5 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400"
            >
              {renderBanner.isPending ? "Rendering..." : "Render Live SVG"}
            </button>
          </div>

          <div className="grid gap-3 md:grid-cols-3">
            <label className="space-y-1 text-xs">
              <span className="text-[var(--text-secondary)]">GitHub Username</span>
              <input
                type="text"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="your-login"
                className="telemetry-input font-mono-code w-full px-3 py-2 text-xs"
              />
            </label>
            <label className="space-y-1 text-xs">
              <span className="text-[var(--text-secondary)]">Display Name</span>
              <input
                type="text"
                value={bannerDisplayName}
                onChange={(e) => setBannerDisplayName(e.target.value)}
                placeholder="YOUR NAME"
                className="telemetry-input w-full px-3 py-2 text-xs"
              />
            </label>
            <label className="space-y-1 text-xs">
              <span className="text-[var(--text-secondary)]">Status Beacon</span>
              <input
                type="text"
                value={bannerStatus}
                onChange={(e) => setBannerStatus(e.target.value)}
                className="telemetry-input font-mono-code w-full px-3 py-2 text-xs"
              />
            </label>
            <label className="space-y-1 text-xs md:col-span-2">
              <span className="text-[var(--text-secondary)]">Subtitle</span>
              <input
                type="text"
                value={bannerSubtitle}
                onChange={(e) => setBannerSubtitle(e.target.value)}
                className="telemetry-input font-mono-code w-full px-3 py-2 text-xs"
              />
            </label>
            <div className="flex items-end gap-3 text-xs">
              <label className="space-y-1">
                <span className="block text-[var(--text-secondary)]">Primary</span>
                <input
                  type="color"
                  value={bannerAccent}
                  onChange={(e) => setBannerAccent(e.target.value)}
                  className="h-9 w-12 cursor-pointer rounded border border-[var(--border-subtle)] bg-transparent"
                />
              </label>
              <label className="space-y-1">
                <span className="block text-[var(--text-secondary)]">Secondary</span>
                <input
                  type="color"
                  value={bannerSecondary}
                  onChange={(e) => setBannerSecondary(e.target.value)}
                  className="h-9 w-12 cursor-pointer rounded border border-[var(--border-subtle)] bg-transparent"
                />
              </label>
              <label className="flex items-center gap-1.5 pb-2">
                <input
                  type="checkbox"
                  checked={bannerAnimated}
                  onChange={(e) => setBannerAnimated(e.target.checked)}
                  className="accent-cyan-500"
                />
                Animated
              </label>
            </div>
            <label className="space-y-1 text-xs md:col-span-3">
              <span className="text-[var(--text-secondary)]">4 Stack Pills (comma-separated)</span>
              <input
                type="text"
                value={bannerPills}
                onChange={(e) => setBannerPills(e.target.value)}
                className="telemetry-input font-mono-code w-full px-3 py-2 text-xs"
              />
            </label>
          </div>

          {renderBanner.error && <ErrorAlert error={renderBanner.error} />}
          {previewPublishBanner.error && <ErrorAlert error={previewPublishBanner.error} />}
          {bannerPublishResult && (
            <div className="rounded-lg border border-emerald-500/35 bg-emerald-500/10 p-3 text-xs text-emerald-700 dark:text-emerald-200">
              Published <span className="font-mono-code">{bannerPublishResult.repository}/assets/banner.svg</span>!
            </div>
          )}

          {bannerSvg && (
            <div className="space-y-3">
              <div className="overflow-hidden rounded-lg border border-[var(--border-subtle)] bg-[#0d1117] p-3">
                <img
                  src={`data:image/svg+xml;charset=utf-8,${encodeURIComponent(bannerSvg)}`}
                  alt="Generated Telemetry HUD SVG Banner"
                  className="w-full rounded"
                />
              </div>
              <div className="flex flex-wrap justify-end gap-2">
                <a
                  href={`data:image/svg+xml;charset=utf-8,${encodeURIComponent(bannerSvg)}`}
                  download="banner.svg"
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] px-3 py-2 text-xs font-medium text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)]"
                >
                  <Download className="h-3.5 w-3.5" />
                  Download banner.svg
                </a>
                <button
                  type="button"
                  disabled={!username.trim() || previewPublishBanner.isPending}
                  onClick={() => previewPublishBanner.mutate()}
                  className="rounded-lg bg-cyan-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-45"
                >
                  Preview & Publish to assets/banner.svg
                </button>
              </div>
            </div>
          )}
        </section>
      ) : tab === "metadata" ? (
        <section className="telemetry-panel space-y-4 p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="flex items-center gap-2 text-base font-semibold">
                <UserPen className="h-4 w-4 text-cyan-400" />
                Public GitHub Profile Fields
              </h2>
              <p className="text-xs text-[var(--text-secondary)]">
                Equivalent to <code className="font-mono-code">github_update_profile</code>. Preview diff before updating.
              </p>
            </div>
            <button
              type="button"
              onClick={() => loadCurrentProfile.mutate()}
              disabled={loadCurrentProfile.isPending}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] px-3 py-1.5 text-xs font-medium text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)]"
            >
              <Download className="h-3.5 w-3.5" />
              {loadCurrentProfile.isPending ? "Loading..." : "Load Current Profile"}
            </button>
          </div>

          {loadCurrentProfile.error && (
            <ErrorAlert error={loadCurrentProfile.error} title="Could not load current profile" />
          )}

          <div className="grid gap-4 md:grid-cols-2">
            <label className="space-y-1 text-xs">
              <span className="font-medium text-[var(--text-secondary)]">Name</span>
              <input
                type="text"
                value={name}
                onChange={(e) => {
                  setName(e.target.value);
                  setDirtyFields((d) => ({ ...d, name: true }));
                }}
                className="telemetry-input w-full px-3 py-2 text-sm"
              />
            </label>
            <label className="space-y-1 text-xs">
              <span className="font-medium text-[var(--text-secondary)]">Company</span>
              <input
                type="text"
                value={company}
                onChange={(e) => {
                  setCompany(e.target.value);
                  setDirtyFields((d) => ({ ...d, company: true }));
                }}
                className="telemetry-input w-full px-3 py-2 text-sm"
              />
            </label>
            <label className="space-y-1 text-xs">
              <span className="font-medium text-[var(--text-secondary)]">Location</span>
              <input
                type="text"
                value={location}
                onChange={(e) => {
                  setLocation(e.target.value);
                  setDirtyFields((d) => ({ ...d, location: true }));
                }}
                className="telemetry-input w-full px-3 py-2 text-sm"
              />
            </label>
            <label className="space-y-1 text-xs">
              <span className="font-medium text-[var(--text-secondary)]">Blog / Website</span>
              <input
                type="text"
                value={blog}
                onChange={(e) => {
                  setBlog(e.target.value);
                  setDirtyFields((d) => ({ ...d, blog: true }));
                }}
                className="telemetry-input w-full px-3 py-2 text-sm"
              />
            </label>
            <label className="space-y-1 text-xs md:col-span-2">
              <span className="font-medium text-[var(--text-secondary)]">Bio</span>
              <textarea
                rows={3}
                value={bio}
                onChange={(e) => {
                  setBio(e.target.value);
                  setDirtyFields((d) => ({ ...d, bio: true }));
                }}
                className="telemetry-input w-full px-3 py-2 text-sm"
              />
            </label>
          </div>

          {previewProfileMutation.error && (
            <ErrorAlert error={previewProfileMutation.error} title="Profile preview failed" />
          )}

          {profileResult && (
            <div className="rounded-lg border border-emerald-500/35 bg-emerald-500/10 p-3.5 text-xs text-emerald-700 dark:text-emerald-200">
              Updated profile fields ({Object.keys(profileResult.updated).join(", ")}).{" "}
              {profileResult.profile_url && (
                <a
                  href={profileResult.profile_url}
                  target="_blank"
                  rel="noreferrer"
                  className="underline"
                >
                  View profile
                </a>
              )}
            </div>
          )}

          <div className="flex justify-end">
            <button
              type="button"
              onClick={() => previewProfileMutation.mutate()}
              disabled={previewProfileMutation.isPending}
              className="inline-flex items-center gap-2 rounded-lg bg-cyan-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
            >
              <Eye className="h-4 w-4" />
              {previewProfileMutation.isPending ? "Previewing..." : "Preview Profile Update"}
            </button>
          </div>
        </section>
      ) : (
        <div className="space-y-5">
          {/* Target repo + tools */}
          <div className="grid gap-4 lg:grid-cols-2">
            {/* Preset Generator */}
            <section className="telemetry-panel space-y-3.5 p-4">
              <div className="flex items-center justify-between">
                <h2 className="flex items-center gap-2 text-sm font-semibold">
                  <Sparkles className="h-4 w-4 text-cyan-400" />
                  Preset Generator
                </h2>
                <StatusBadge variant="cyan">GitHub-safe Markdown</StatusBadge>
              </div>

              <div className="grid gap-3 sm:grid-cols-2">
                <label className="space-y-1 text-xs">
                  <span className="text-[var(--text-secondary)]">GitHub Username</span>
                  <input
                    type="text"
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    placeholder="your-login"
                    className="telemetry-input font-mono-code w-full px-2.5 py-1.5 text-xs"
                  />
                </label>
                <label className="space-y-1 text-xs">
                  <span className="text-[var(--text-secondary)]">Preset Style</span>
                  <select
                    value={style}
                    onChange={(e) => setStyle(e.target.value as PresetStyle)}
                    className="telemetry-input w-full px-2.5 py-1.5 text-xs"
                  >
                    <option value="Telemetry HUD">Telemetry HUD</option>
                    <option value="Cyber-Minimal">Cyber-Minimal</option>
                    <option value="Monochrome Glass">Monochrome Glass</option>
                  </select>
                </label>
              </div>

              <label className="block space-y-1 text-xs">
                <span className="text-[var(--text-secondary)]">Headline</span>
                <input
                  type="text"
                  value={headline}
                  onChange={(e) => setHeadline(e.target.value)}
                  className="telemetry-input w-full px-2.5 py-1.5 text-xs"
                />
              </label>

              <label className="block space-y-1 text-xs">
                <span className="text-[var(--text-secondary)]">Stack (comma-separated)</span>
                <input
                  type="text"
                  value={stackText}
                  onChange={(e) => setStackText(e.target.value)}
                  className="telemetry-input font-mono-code w-full px-2.5 py-1.5 text-xs"
                />
              </label>

              <div className="space-y-2">
                <div className="flex items-center justify-between text-xs">
                  <span className="text-[var(--text-secondary)]">Featured Projects</span>
                  <button
                    type="button"
                    onClick={() =>
                      setProjects((prev) => [...prev, { name: "", url: "", description: "" }])
                    }
                    className="inline-flex items-center gap-1 text-cyan-500 hover:underline"
                  >
                    <Plus className="h-3.5 w-3.5" />
                    Add Project
                  </button>
                </div>
                {projects.map((proj, idx) => (
                  <div key={idx} className="grid grid-cols-[1fr_1fr_auto] gap-1.5">
                    <input
                      type="text"
                      placeholder="Name"
                      value={proj.name}
                      onChange={(e) =>
                        setProjects((prev) =>
                          prev.map((item, i) => (i === idx ? { ...item, name: e.target.value } : item)),
                        )
                      }
                      className="telemetry-input px-2 py-1 text-xs"
                    />
                    <input
                      type="text"
                      placeholder="URL"
                      value={proj.url}
                      onChange={(e) =>
                        setProjects((prev) =>
                          prev.map((item, i) => (i === idx ? { ...item, url: e.target.value } : item)),
                        )
                      }
                      className="telemetry-input px-2 py-1 text-xs"
                    />
                    <button
                      type="button"
                      aria-label="Remove project"
                      onClick={() => setProjects((prev) => prev.filter((_, i) => i !== idx))}
                      className="rounded p-1 text-rose-400 hover:bg-rose-500/10"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                    <input
                      type="text"
                      placeholder="Concise outcome description"
                      value={proj.description}
                      onChange={(e) =>
                        setProjects((prev) =>
                          prev.map((item, i) =>
                            i === idx ? { ...item, description: e.target.value } : item,
                          ),
                        )
                      }
                      className="telemetry-input col-span-3 px-2 py-1 text-xs"
                    />
                  </div>
                ))}
              </div>

              {generatePreset.error && <ErrorAlert error={generatePreset.error} title="Preset generation failed" />}

              <button
                type="button"
                onClick={() => generatePreset.mutate()}
                disabled={!username.trim() || generatePreset.isPending}
                className="w-full rounded-lg bg-cyan-500/15 px-3 py-2 text-xs font-semibold text-cyan-600 hover:bg-cyan-500/25 dark:text-cyan-300 disabled:opacity-45"
              >
                Generate Preset Markdown
              </button>
            </section>

            {/* LLM-free Workspace Context Synthesis */}
            <section className="telemetry-panel space-y-3.5 p-4">
              <div className="flex items-center justify-between">
                <h2 className="flex items-center gap-2 text-sm font-semibold">
                  <FolderSearch className="h-4 w-4 text-emerald-400" />
                  Workspace Context Synthesis
                </h2>
                <StatusBadge variant="emerald">LLM-Free</StatusBadge>
              </div>
              <p className="text-xs text-[var(--text-secondary)]">
                Inventories local project files (README, pyproject, package.json, Dockerfile, etc.) and preserves{" "}
                <code className="font-mono-code">&lt;!-- BEGIN:NAME --&gt;</code> blocks from your live profile README.
              </p>

              <label className="block space-y-1 text-xs">
                <span className="text-[var(--text-secondary)]">Local Workspace Directory</span>
                <input
                  type="text"
                  value={workspacePath}
                  onChange={(e) => setWorkspacePath(e.target.value)}
                  placeholder="Select from Local Repos sidebar or enter path"
                  className="telemetry-input font-mono-code w-full px-2.5 py-1.5 text-xs"
                />
              </label>

              <label className="flex items-center gap-2 text-xs text-[var(--text-secondary)]">
                <input
                  type="checkbox"
                  checked={preserveBlocks}
                  onChange={(e) => setPreserveBlocks(e.target.checked)}
                  className="accent-cyan-500"
                />
                Preserve existing <code className="font-mono-code">&lt;!-- BEGIN:NAME --&gt;</code> marked blocks
              </label>

              {synthesizeWorkspace.error && (
                <ErrorAlert error={synthesizeWorkspace.error} title="Workspace synthesis failed" />
              )}

              <button
                type="button"
                onClick={() => synthesizeWorkspace.mutate()}
                disabled={!workspacePath.trim() || !username.trim() || synthesizeWorkspace.isPending}
                className="w-full rounded-lg border border-emerald-500/35 bg-emerald-500/12 px-3 py-2 text-xs font-semibold text-emerald-700 hover:bg-emerald-500/20 dark:text-emerald-300 disabled:opacity-45"
              >
                {synthesizeWorkspace.isPending ? "Scanning Workspace..." : "Scan Workspace & Seed README"}
              </button>

              {synthesisInfo && (
                <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-3 text-xs space-y-1">
                  <div className="font-mono-code text-[11px] text-[var(--text-primary)]">
                    Scanned {synthesisInfo.files_considered} signal file(s) •{" "}
                    {synthesisInfo.preserved_block_names.length} preserved block(s)
                  </div>
                  <div className="text-[11px] text-[var(--text-muted)]">{synthesisInfo.note}</div>
                </div>
              )}
            </section>
          </div>

          {/* README Editor + Publish */}
          <section className="telemetry-panel space-y-4 p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-semibold">
                  README Editor ({username ? `${username}/${username}` : "username/username"})
                </h2>
                <p className="text-xs text-[var(--text-secondary)]">
                  Load existing README, edit Markdown, inspect unified diff, then confirm commit via GitHub Contents API.
                </p>
              </div>
              <div className="flex items-center gap-2">
                <div className="inline-flex rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-0.5 text-[11px]">
                  {(["edit", "split", "preview"] as const).map((mode) => (
                    <button
                      key={mode}
                      type="button"
                      onClick={() => setEditorView(mode)}
                      className={`rounded px-2.5 py-1 capitalize transition ${
                        editorView === mode
                          ? "bg-cyan-500/20 font-semibold text-cyan-600 dark:text-cyan-300"
                          : "text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                      }`}
                    >
                      {mode}
                    </button>
                  ))}
                </div>
                <button
                  type="button"
                  onClick={() => loadRemoteReadme.mutate()}
                  disabled={!username.trim() || loadRemoteReadme.isPending}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] px-3 py-1.5 text-xs font-medium text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)] disabled:opacity-45"
                >
                  <Download className="h-3.5 w-3.5" />
                  {loadRemoteReadme.isPending ? "Fetching..." : "Load Remote README"}
                </button>
              </div>
            </div>

            {loadRemoteReadme.error && (
              <ErrorAlert error={loadRemoteReadme.error} title="Could not fetch remote README" />
            )}

            <div className={editorView === "split" ? "grid gap-4 lg:grid-cols-2" : ""}>
              {editorView !== "preview" && (
                <textarea
                  rows={16}
                  value={readmeContent}
                  onChange={(e) => setReadmeContent(e.target.value)}
                  placeholder="# username&#10;Write or generate your GitHub profile README Markdown here..."
                  className="telemetry-input font-mono-code w-full p-3.5 text-xs leading-5"
                />
              )}
              {editorView !== "edit" && (
                <div
                  aria-label="Rendered Markdown Preview"
                  className="max-h-[420px] overflow-auto rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-4 text-sm leading-6 [&_code]:rounded [&_code]:bg-[var(--bg-elevated)] [&_code]:px-1 [&_h1]:mb-2 [&_h1]:text-xl [&_h1]:font-bold [&_h2]:mt-4 [&_h2]:mb-2 [&_h2]:border-b [&_h2]:border-[var(--border-subtle)] [&_h2]:pb-1 [&_h2]:text-base [&_h2]:font-semibold [&_pre]:my-2 [&_pre]:overflow-auto [&_pre]:rounded [&_pre]:bg-[var(--bg-elevated)] [&_pre]:p-3 [&_table]:my-2 [&_table]:w-full [&_table]:border-collapse [&_td]:border [&_td]:border-[var(--border-subtle)] [&_td]:px-2 [&_td]:py-1 [&_th]:border [&_th]:border-[var(--border-subtle)] [&_th]:bg-[var(--bg-elevated)] [&_th]:px-2 [&_th]:py-1 [&_ul]:list-disc [&_ul]:pl-5"
                  dangerouslySetInnerHTML={{
                    __html:
                      sanitizedPreviewHtml ||
                      '<p class="text-xs opacity-60">Live Markdown preview appears here...</p>',
                  }}
                />
              )}
            </div>

            <div className="grid gap-3 md:grid-cols-3">
              <label className="space-y-1 text-xs md:col-span-2">
                <span className="text-[var(--text-secondary)]">Commit Message</span>
                <input
                  type="text"
                  value={commitMessage}
                  onChange={(e) => setCommitMessage(e.target.value)}
                  className="telemetry-input w-full px-3 py-2 text-xs"
                />
              </label>
              <label className="space-y-1 text-xs">
                <span className="text-[var(--text-secondary)]">Branch (optional)</span>
                <input
                  type="text"
                  value={branch}
                  onChange={(e) => setBranch(e.target.value)}
                  placeholder="default branch"
                  className="telemetry-input font-mono-code w-full px-3 py-2 text-xs"
                />
              </label>
            </div>

            {previewReadmeMutation.error && (
              <ErrorAlert error={previewReadmeMutation.error} title="README preview failed" />
            )}

            {readmeResult && (
              <div className="rounded-lg border border-emerald-500/35 bg-emerald-500/10 p-3.5 text-xs text-emerald-700 dark:text-emerald-200">
                Committed README.md to <span className="font-mono-code">{readmeResult.repository}</span>{" "}
                {readmeResult.commit_sha && (
                  <span className="font-mono-code">({readmeResult.commit_sha.slice(0, 8)})</span>
                )}
                .{" "}
                {readmeResult.commit_url && (
                  <a
                    href={readmeResult.commit_url}
                    target="_blank"
                    rel="noreferrer"
                    className="underline"
                  >
                    View commit
                  </a>
                )}
              </div>
            )}

            <div className="flex justify-end">
              <button
                type="button"
                onClick={() => previewReadmeMutation.mutate()}
                disabled={!username.trim() || !readmeContent.trim() || previewReadmeMutation.isPending}
                className="inline-flex items-center gap-2 rounded-lg bg-cyan-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-45"
              >
                <Eye className="h-4 w-4" />
                {previewReadmeMutation.isPending ? "Generating Diff..." : "Preview README Diff & Publish"}
              </button>
            </div>
          </section>
        </div>
      )}

      {/* Profile Update Modal */}
      <ConfirmMutationModal
        open={Boolean(profilePreview)}
        title="Confirm Public GitHub Profile Update"
        warning={profilePreview?.warning || "Public profile changes are externally visible."}
        confirmLabel="Apply Profile Changes"
        expiresAt={profilePreview?.expires_at}
        isSubmitting={executeProfileMutation.isPending}
        error={executeProfileMutation.error}
        onClose={() => setProfilePreview(null)}
        onConfirm={() => {
          if (profilePreview) executeProfileMutation.mutate(profilePreview.preview_token);
        }}
      >
        {profilePreview && (
          <div className="overflow-hidden rounded-lg border border-[var(--border-subtle)]">
            <table className="w-full text-left text-xs">
              <thead className="bg-[var(--bg-elevated)] font-mono-code uppercase text-[var(--text-muted)]">
                <tr>
                  <th className="px-3 py-2">Field</th>
                  <th className="px-3 py-2">Current</th>
                  <th className="px-3 py-2">New Value</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-subtle)]">
                {Object.entries(profilePreview.would_update).map(([k, v]) => (
                  <tr key={k}>
                    <td className="font-mono-code px-3 py-2 font-semibold">{k}</td>
                    <td className="px-3 py-2 text-[var(--text-muted)]">
                      {profilePreview.current[k] || "(empty)"}
                    </td>
                    <td className="px-3 py-2 text-emerald-600 dark:text-emerald-300">{v}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </ConfirmMutationModal>

      {/* README Publish Modal */}
      <ConfirmMutationModal
        open={Boolean(readmePreview)}
        title={`Confirm README Commit (${readmePreview?.repository || ""})`}
        warning={readmePreview?.warning || "Public README change via GitHub Contents API."}
        confirmLabel="Commit README to GitHub"
        expiresAt={readmePreview?.expires_at}
        isSubmitting={executeReadmeMutation.isPending}
        error={executeReadmeMutation.error}
        onClose={() => setReadmePreview(null)}
        onConfirm={() => {
          if (readmePreview) executeReadmeMutation.mutate(readmePreview.preview_token);
        }}
      >
        {readmePreview && (
          <div className="space-y-2">
            <div className="font-mono-code text-xs text-[var(--text-secondary)]">
              Target: {readmePreview.repository}/README.md ({readmePreview.exists ? "update" : "create"})
            </div>
            <UnifiedDiffViewer diff={readmePreview.diff} />
          </div>
        )}
      </ConfirmMutationModal>
      {/* Banner Publish Modal */}
      <ConfirmMutationModal
        open={Boolean(bannerPublishPreview)}
        title={`Confirm SVG Banner Commit (${bannerPublishPreview?.repository || ""})`}
        warning={bannerPublishPreview?.warning || "Commits assets/banner.svg to your public profile repository."}
        confirmLabel="Publish banner.svg"
        expiresAt={bannerPublishPreview?.expires_at}
        isSubmitting={execPublishBanner.isPending}
        error={execPublishBanner.error}
        onClose={() => setBannerPublishPreview(null)}
        onConfirm={() => {
          if (bannerPublishPreview) execPublishBanner.mutate(bannerPublishPreview.preview_token);
        }}
      >
        {bannerPublishPreview && <UnifiedDiffViewer diff={bannerPublishPreview.diff} />}
      </ConfirmMutationModal>
    </div>
  );
}
