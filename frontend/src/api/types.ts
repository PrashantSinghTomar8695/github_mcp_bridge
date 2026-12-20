export interface ApiErrorEnvelope {
  error: {
    code: string;
    message: string;
    details?: Record<string, unknown>;
    recovery?: string | null;
    request_id?: string | null;
  };
}

export interface TokenStatus {
  configured: boolean;
  source: "env" | "session_override" | "none";
  token_hint: string;
}

export interface PublicConfigSnapshot {
  github_api_url: string;
  github_default_repo: string;
  allowed_repo_roots: string[];
  context_max_files: number;
  data_dir: string;
  screenshot_dir: string;
  token_status: TokenStatus;
}

export interface SessionBootstrapResponse {
  csrf_token: string;
  version: string;
  config: PublicConfigSnapshot;
}

export interface HealthResponse {
  status: "ok";
  version: string;
  sqlite_ready: boolean;
  playwright_chromium_installed: boolean;
}

export interface AuthStatusResult {
  authenticated: boolean;
  login?: string | null;
  name?: string | null;
  profile_url?: string | null;
  avatar_url?: string | null;
  token_type: string;
  permissions_note: string;
  rate_limit: {
    limit?: number;
    remaining?: number;
    used?: number;
    reset?: number;
  };
}

export interface RepoValidationResult {
  repository: string;
  url?: string | null;
  private?: boolean | null;
  default_branch?: string | null;
  permissions: Record<string, boolean>;
  archived?: boolean | null;
}

export interface CurrentProfileFields {
  login?: string | null;
  bio?: string | null;
  name?: string | null;
  location?: string | null;
  blog?: string | null;
  company?: string | null;
  profile_url?: string | null;
}

export interface ProfileUpdatePreview {
  dry_run: boolean;
  would_update: Record<string, string>;
  current: Record<string, string | null>;
  warning: string;
  preview_token: string;
  expires_at: string;
}

export interface ProfileUpdateResult {
  updated: Record<string, string | null>;
  profile_url?: string | null;
  audit_id?: number | null;
}

export interface ReadmeCurrentResult {
  repository: string;
  path: string;
  exists: boolean;
  content: string;
  sha?: string | null;
  branch?: string | null;
}

export interface ReadmePreviewResult {
  repository: string;
  path: string;
  exists: boolean;
  diff: string;
  new_content: string;
  branch?: string | null;
  warning?: string | null;
  preview_token: string;
  expires_at: string;
}

export interface ReadmeWriteResult {
  updated: boolean;
  repository: string;
  path: string;
  commit_sha?: string | null;
  commit_url?: string | null;
  profile_url?: string | null;
  audit_id?: number | null;
}

export interface ContextSynthesisResult {
  workspace: string;
  files_considered: number;
  context_files: string[];
  languages: string[];
  preserved_block_names: string[];
  suggested_readme: string;
  note: string;
}

export interface FuturisticProfileResult {
  style: string;
  path: string;
  content: string;
  github_markdown_safe: boolean;
  notes: string[];
}

export interface GitFileStatus {
  path: string;
  index_status: string;
  worktree_status: string;
  untracked: boolean;
}

export interface GitStatusResult {
  path: string;
  branch: string;
  status: string;
  remotes: string;
  clean: boolean;
  files: GitFileStatus[];
}

export interface GitRemoteDetail {
  name: string;
  url: string;
  transport: "ssh" | "https";
}

export interface GitAuthStatusResult {
  remotes: GitRemoteDetail[];
  credential_helper_configured: boolean;
  note: string;
}

export interface GitPullPreview {
  dry_run: boolean;
  path: string;
  remote: string;
  branch: string;
  strategy: "ff-only" | "rebase";
  command: string;
  preview_token: string;
  expires_at: string;
}

export interface GitPullResult {
  pulled: boolean;
  stdout?: string | null;
  status?: string | null;
  error?: string | null;
  conflict_or_dirty_state?: string | null;
  recovery?: string | null;
  audit_id?: number | null;
}

export interface GitCommitPreview {
  dry_run: boolean;
  paths: string[];
  tracked_diff: string;
  untracked_paths: string;
  message: string;
  warning: string;
  preview_token: string;
  expires_at: string;
}

export interface GitCommitResult {
  committed: boolean;
  commit_sha: string;
  branch: string;
  summary: string;
  audit_id?: number | null;
}

export interface GitPushPreview {
  dry_run: boolean;
  remote: string;
  branch: string;
  is_protected_name: boolean;
  allow_main_push: boolean;
  branch_protection: Record<string, unknown>;
  dry_run_output: string;
  warning: string;
  preview_token: string;
  expires_at: string;
}

export interface GitPushResult {
  pushed: boolean;
  remote: string;
  branch: string;
  commit_sha: string;
  stdout: string;
  stderr: string;
  branch_protection: Record<string, unknown>;
  audit_id?: number | null;
}

export interface DiscoveredRepo {
  path: string;
  name: string;
  branch: string;
  clean: boolean;
  is_favorite: boolean;
  favorite_id?: number | null;
  label?: string | null;
}

export interface FavoriteRepo {
  id: number;
  path: string;
  label: string;
  last_used_at?: string | null;
  created_at: string;
}

export interface ScreenshotResult {
  id?: number | null;
  screenshot_path: string;
  image_url?: string | null;
  mime_type: string;
  base64_png?: string | null;
  url: string;
  viewport: { width: number; height: number };
  viewport_name: "desktop" | "tablet" | "mobile";
  color_scheme: "dark" | "light" | "no-preference";
  full_page: boolean;
  selector?: string | null;
  http_status?: number | null;
  created_at?: string | null;
}

export interface ScreenshotRecord {
  id: number;
  url: string;
  viewport: string;
  color_scheme: string;
  full_page: boolean;
  selector?: string | null;
  file_path: string;
  image_url: string;
  http_status?: number | null;
  created_at: string;
}

export interface AuditEvent {
  id: number;
  timestamp: string;
  category: string;
  action: string;
  phase: "preview" | "execute" | "read";
  status: "success" | "error" | "blocked";
  target: string;
  summary: string;
  details: Record<string, unknown>;
  commit_sha?: string | null;
  error_code?: string | null;
  request_id?: string | null;
}

export interface AuditListResponse {
  items: AuditEvent[];
  total: number;
  limit: number;
  offset: number;
}
