from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


# ---------- Preview Token ----------

class PreviewReceipt(BaseModel):
    preview_token: str
    action: str
    expires_at: datetime


# ---------- GitHub Auth & Repositories ----------

class AuthStatusResult(BaseModel):
    authenticated: bool
    login: Optional[str] = None
    name: Optional[str] = None
    profile_url: Optional[str] = None
    avatar_url: Optional[str] = None
    token_type: str
    permissions_note: str
    rate_limit: dict[str, Any] = Field(default_factory=dict)


class RepoValidationResult(BaseModel):
    repository: str
    url: Optional[str] = None
    description: Optional[str] = None
    topics: list[str] = Field(default_factory=list)
    private: Optional[bool] = None
    default_branch: Optional[str] = None
    permissions: dict[str, Any] = Field(default_factory=dict)
    archived: Optional[bool] = None


class RepoCreatePreview(BaseModel):
    dry_run: bool = True
    name: str
    description: str = ""
    private: bool = True
    auto_init: bool = False
    warning: str
    preview_token: Optional[str] = None
    expires_at: Optional[datetime] = None


class RepoCreateResult(BaseModel):
    created: bool = True
    repository: str
    url: Optional[str] = None
    clone_url: Optional[str] = None
    private: bool
    default_branch: Optional[str] = None
    audit_id: Optional[int] = None


class RepoMetaPreview(BaseModel):
    dry_run: bool = True
    repository: str
    current_description: Optional[str] = None
    new_description: Optional[str] = None
    current_topics: list[str] = Field(default_factory=list)
    new_topics: Optional[list[str]] = None
    warning: str
    preview_token: Optional[str] = None
    expires_at: Optional[datetime] = None


class RepoMetaResult(BaseModel):
    updated: bool = True
    repository: str
    description: Optional[str] = None
    topics: list[str] = Field(default_factory=list)
    audit_id: Optional[int] = None


class RepoFilePreview(BaseModel):
    dry_run: bool = True
    repository: str
    path: str
    exists: bool
    base_sha: Optional[str] = None
    diff: str
    branch: Optional[str] = None
    message: str
    warning: str
    preview_token: Optional[str] = None
    expires_at: Optional[datetime] = None


class RepoFileWriteResult(BaseModel):
    updated: bool = True
    repository: str
    path: str
    commit_sha: Optional[str] = None
    commit_url: Optional[str] = None
    audit_id: Optional[int] = None


class PullRequestSummary(BaseModel):
    number: int
    title: str
    state: str
    html_url: str
    head: str
    base: str
    user: Optional[str] = None
    draft: bool = False
    updated_at: Optional[str] = None


class PullRequestPreview(BaseModel):
    dry_run: bool = True
    repository: str
    title: str
    body: str
    head: str
    base: str
    draft: bool = False
    warning: str
    preview_token: Optional[str] = None
    expires_at: Optional[datetime] = None


class PullRequestResult(BaseModel):
    created: bool = True
    number: int
    title: str
    html_url: str
    audit_id: Optional[int] = None


class WorkflowRunSummary(BaseModel):
    id: int
    name: str
    status: Optional[str] = None
    conclusion: Optional[str] = None
    head_branch: Optional[str] = None
    head_sha: Optional[str] = None
    html_url: str
    created_at: Optional[str] = None


class ReleaseSummary(BaseModel):
    id: int
    tag_name: str
    name: Optional[str] = None
    draft: bool = False
    prerelease: bool = False
    html_url: str
    published_at: Optional[str] = None


class ReleaseDraftNotes(BaseModel):
    repository: str
    latest_tag: Optional[str] = None
    commits_count: int = 0
    suggested_notes: str


class ReleasePreview(BaseModel):
    dry_run: bool = True
    repository: str
    tag_name: str
    name: str
    body: str
    target_commitish: Optional[str] = None
    draft: bool = False
    prerelease: bool = False
    warning: str
    preview_token: Optional[str] = None
    expires_at: Optional[datetime] = None


class ReleaseResult(BaseModel):
    created: bool = True
    id: int
    tag_name: str
    html_url: str
    audit_id: Optional[int] = None


# ---------- GitHub Profile & README ----------

class CurrentProfileFields(BaseModel):
    login: Optional[str] = None
    bio: Optional[str] = None
    name: Optional[str] = None
    location: Optional[str] = None
    blog: Optional[str] = None
    company: Optional[str] = None
    profile_url: Optional[str] = None


class ProfileUpdatePreview(BaseModel):
    dry_run: bool = True
    would_update: dict[str, str]
    current: dict[str, Optional[str]]
    warning: str
    preview_token: Optional[str] = None
    expires_at: Optional[datetime] = None


class ProfileUpdateResult(BaseModel):
    updated: dict[str, Optional[str]]
    profile_url: Optional[str] = None
    audit_id: Optional[int] = None


class ReadmeCurrentResult(BaseModel):
    repository: str
    path: str = "README.md"
    exists: bool
    content: str
    sha: Optional[str] = None
    branch: Optional[str] = None


class ReadmePreviewResult(BaseModel):
    repository: str
    path: str = "README.md"
    exists: bool
    base_sha: Optional[str] = None
    diff: str
    new_content: str
    branch: Optional[str] = None
    warning: Optional[str] = None
    preview_token: Optional[str] = None
    expires_at: Optional[datetime] = None


class ReadmeWriteResult(BaseModel):
    updated: bool = True
    repository: str
    path: str = "README.md"
    commit_sha: Optional[str] = None
    commit_url: Optional[str] = None
    profile_url: Optional[str] = None
    audit_id: Optional[int] = None


class ContextSynthesisResult(BaseModel):
    workspace: str
    files_considered: int
    context_files: list[str]
    languages: list[str] = Field(default_factory=list)
    preserved_block_names: list[str] = Field(default_factory=list)
    suggested_readme: str
    note: str


class ProjectItem(BaseModel):
    name: str = "Project"
    url: str = "#"
    description: str = "Add a concise outcome."


class FuturisticProfileResult(BaseModel):
    style: str
    path: str = "README.md"
    content: str
    github_markdown_safe: bool = True
    notes: list[str]


# ---------- Local Git ----------

class GitFileStatus(BaseModel):
    path: str
    index_status: str
    worktree_status: str
    untracked: bool = False


class GitStatusResult(BaseModel):
    path: str
    branch: str
    status: str
    remotes: str
    clean: bool
    files: list[GitFileStatus] = Field(default_factory=list)


class GitRemoteDetail(BaseModel):
    name: str
    url: str
    transport: Literal["ssh", "https"]


class GitAuthStatusResult(BaseModel):
    remotes: list[GitRemoteDetail]
    credential_helper_configured: bool
    note: str


class GitPullPreview(BaseModel):
    dry_run: bool = True
    path: str
    remote: str
    branch: str
    strategy: Literal["ff-only", "rebase"]
    command: str
    preview_token: Optional[str] = None
    expires_at: Optional[datetime] = None


class GitPullResult(BaseModel):
    pulled: bool
    stdout: Optional[str] = None
    status: Optional[str] = None
    error: Optional[str] = None
    conflict_or_dirty_state: Optional[str] = None
    recovery: Optional[str] = None
    audit_id: Optional[int] = None


class GitCommitPreview(BaseModel):
    dry_run: bool = True
    paths: list[str]
    tracked_diff: str
    untracked_paths: str
    message: str
    warning: str
    safety_warnings: list[str] = Field(default_factory=list)
    preview_token: Optional[str] = None
    expires_at: Optional[datetime] = None


class GitCommitResult(BaseModel):
    committed: bool = True
    commit_sha: str
    branch: str
    summary: str
    audit_id: Optional[int] = None


class GitBranchListResult(BaseModel):
    current: str
    branches: list[str]


class GitBranchPreview(BaseModel):
    dry_run: bool = True
    path: str
    branch: str
    create: bool = False
    command: str
    warning: str
    preview_token: Optional[str] = None
    expires_at: Optional[datetime] = None


class GitBranchResult(BaseModel):
    switched: bool = True
    branch: str
    created: bool = False
    audit_id: Optional[int] = None


class GitRemotePreview(BaseModel):
    dry_run: bool = True
    path: str
    name: str
    url: str
    command: str
    warning: str
    preview_token: Optional[str] = None
    expires_at: Optional[datetime] = None


class GitRemoteResult(BaseModel):
    added: bool = True
    name: str
    url: str
    audit_id: Optional[int] = None


class GitLogEntry(BaseModel):
    sha: str
    short_sha: str
    subject: str
    author: str
    date: str


class GitStashPreview(BaseModel):
    dry_run: bool = True
    path: str
    action: Literal["push", "pop"]
    message: Optional[str] = None
    command: str
    warning: str
    preview_token: Optional[str] = None
    expires_at: Optional[datetime] = None


class GitStashResult(BaseModel):
    ok: bool = True
    action: Literal["push", "pop"]
    stdout: str
    audit_id: Optional[int] = None


class GitPushPreview(BaseModel):
    dry_run: bool = True
    remote: str
    branch: str
    is_protected_name: bool = False
    allow_main_push: bool = False
    branch_protection: dict[str, Any]
    dry_run_output: str
    warning: str
    preview_token: Optional[str] = None
    expires_at: Optional[datetime] = None


class GitPushResult(BaseModel):
    pushed: bool = True
    remote: str
    branch: str
    commit_sha: str
    stdout: str
    stderr: str
    branch_protection: dict[str, Any]
    audit_id: Optional[int] = None


class DiscoveredRepo(BaseModel):
    path: str
    name: str
    branch: str
    clean: bool
    is_favorite: bool = False
    favorite_id: Optional[int] = None
    label: Optional[str] = None


class FavoriteRepo(BaseModel):
    id: int
    path: str
    label: str
    last_used_at: Optional[str] = None
    created_at: str


# ---------- Playwright Screenshots ----------

ViewportName = Literal["desktop", "tablet", "mobile"]
ColorSchemeName = Literal["dark", "light", "no-preference"]
WaitUntilName = Literal["load", "domcontentloaded", "networkidle"]


class ScreenshotResult(BaseModel):
    id: Optional[int] = None
    screenshot_path: str
    image_url: Optional[str] = None
    mime_type: str = "image/png"
    base64_png: Optional[str] = None
    url: str
    viewport: dict[str, int]
    viewport_name: ViewportName
    color_scheme: ColorSchemeName
    full_page: bool = True
    selector: Optional[str] = None
    http_status: Optional[int] = None
    created_at: Optional[str] = None


class ScreenshotRecord(BaseModel):
    id: int
    url: str
    viewport: str
    color_scheme: str
    full_page: bool
    selector: Optional[str] = None
    file_path: str
    image_url: str
    http_status: Optional[int] = None
    created_at: str


# ---------- Audit Log ----------

class AuditEvent(BaseModel):
    id: int
    timestamp: str
    category: str
    action: str
    phase: Literal["preview", "execute", "read"]
    status: Literal["success", "error", "blocked"]
    target: str
    summary: str
    details: dict[str, Any] = Field(default_factory=dict)
    commit_sha: Optional[str] = None
    error_code: Optional[str] = None
    request_id: Optional[str] = None
