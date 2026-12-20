from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

from github_bridge.core.config import PublicConfigSnapshot
from github_bridge.core.models import (
    AuditEvent,
    ColorSchemeName,
    ProjectItem,
    ViewportName,
    WaitUntilName,
)


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    version: str
    sqlite_ready: bool
    playwright_chromium_installed: bool


class SessionBootstrapResponse(BaseModel):
    csrf_token: str
    version: str
    config: PublicConfigSnapshot


class SettingsUpdateRequest(BaseModel):
    github_default_repo: Optional[str] = None
    allowed_repo_roots: Optional[list[str]] = None
    context_max_files: Optional[int] = Field(default=None, ge=1, le=2000)
    session_github_token: Optional[str] = None
    clear_session_token: bool = False
    persist_to_env: bool = False


class McpConfigSnippetResponse(BaseModel):
    python_path: str
    cwd: str
    snippet_json: str


class ValidateRepoRequest(BaseModel):
    repository: Optional[str] = None


class ProfileUpdatePreviewRequest(BaseModel):
    bio: Optional[str] = None
    name: Optional[str] = None
    location: Optional[str] = None
    blog: Optional[str] = None
    company: Optional[str] = None


class ConfirmExecuteRequest(BaseModel):
    preview_token: str = Field(..., min_length=8)
    confirm: bool = False


class GenerateProfileRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=39)
    style: Literal["Cyber-Minimal", "Telemetry HUD", "Monochrome Glass"] = "Telemetry HUD"
    headline: str = "Systems • Automation • Developer Tooling"
    projects: list[ProjectItem] = Field(default_factory=list)
    stack: list[str] = Field(default_factory=lambda: ["Linux", "Python", "Bash", "Git", "CI/CD"])


class ContextSynthesisRequest(BaseModel):
    workspace_path: str = Field(..., min_length=1)
    username: str = Field(..., min_length=1, max_length=39)
    preserve_marked_blocks: bool = True


class ReadmePreviewRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=39)
    new_content: str
    message: str = "Update profile README"
    branch: Optional[str] = None


class GitRepoPathRequest(BaseModel):
    repo_path: str = Field(..., min_length=1)


class FavoriteRepoRequest(BaseModel):
    path: str = Field(..., min_length=1)
    label: Optional[str] = None


class GitPullPreviewRequest(BaseModel):
    repo_path: str = Field(..., min_length=1)
    remote: str = "origin"
    branch: Optional[str] = None
    strategy: Literal["ff-only", "rebase"] = "ff-only"


class GitCommitPreviewRequest(BaseModel):
    repo_path: str = Field(..., min_length=1)
    paths: list[str] = Field(..., min_length=1)
    message: str = Field(..., min_length=1)


class GitPushPreviewRequest(BaseModel):
    repo_path: str = Field(..., min_length=1)
    remote: str = "origin"
    branch: Optional[str] = None
    allow_main_push: bool = False


class CaptureScreenshotRequest(BaseModel):
    url: str = Field(..., min_length=1)
    viewport: ViewportName = "desktop"
    color_scheme: ColorSchemeName = "dark"
    full_page: bool = True
    selector: Optional[str] = None
    wait_until: WaitUntilName = "networkidle"
    settle_ms: int = Field(default=500, ge=0, le=10000)


class AuditListResponse(BaseModel):
    items: list[AuditEvent]
    total: int
    limit: int
    offset: int


class RepoCreatePreviewRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: str = ""
    private: bool = True
    auto_init: bool = False


class RepoMetaPreviewRequest(BaseModel):
    repository: Optional[str] = None
    description: Optional[str] = None
    topics: Optional[list[str]] = None


class RepoFilePreviewRequest(BaseModel):
    repository: Optional[str] = None
    path: str = Field(..., min_length=1)
    new_content: str
    message: str = "Update file"
    branch: Optional[str] = None


class PullRequestPreviewRequest(BaseModel):
    repository: Optional[str] = None
    title: str = Field(..., min_length=1)
    head: str = Field(..., min_length=1)
    base: Optional[str] = None
    body: str = ""
    draft: bool = False


class RerunWorkflowPreviewRequest(BaseModel):
    repository: Optional[str] = None
    run_id: int = Field(..., ge=1)


class ReleasePreviewRequest(BaseModel):
    repository: Optional[str] = None
    tag_name: str = Field(..., min_length=1)
    name: Optional[str] = None
    body: str = ""
    target_commitish: Optional[str] = None
    draft: bool = False
    prerelease: bool = False


class BannerSvgRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=39)
    display_name: str = ""
    subtitle: str = "SYSTEMS & EDGE COMPUTE  •  LOCAL-FIRST  •  FULL-STACK"
    pills: list[str] = Field(default_factory=lambda: ["PYTHON · TS", "FASTAPI · REACT", "MCP · GIT", "PLAYWRIGHT"])
    accent: str = "#22D3EE"
    secondary: str = "#6366F1"
    status_text: str = "SYSTEMS ONLINE"
    animated: bool = True


class BannerSvgResponse(BaseModel):
    svg: str


class GitBranchPreviewRequest(BaseModel):
    repo_path: str = Field(..., min_length=1)
    branch: str = Field(..., min_length=1)
    create: bool = False


class GitRemotePreviewRequest(BaseModel):
    repo_path: str = Field(..., min_length=1)
    name: str = Field(default="origin", min_length=1)
    url: str = Field(..., min_length=1)


class GitFileDiffRequest(BaseModel):
    repo_path: str = Field(..., min_length=1)
    path: str = Field(..., min_length=1)


class GitCommitDiffRequest(BaseModel):
    repo_path: str = Field(..., min_length=1)
    sha: str = Field(..., min_length=4, max_length=40)


class GitStashPreviewRequest(BaseModel):
    repo_path: str = Field(..., min_length=1)
    action: Literal["push", "pop"] = "push"
    message: Optional[str] = None


class CaptureMatrixRequest(BaseModel):
    url: str = Field(..., min_length=1)
    viewports: list[ViewportName] = Field(default_factory=lambda: ["desktop", "mobile"])
    color_schemes: list[ColorSchemeName] = Field(default_factory=lambda: ["dark", "light"])
    full_page: bool = True
    selector: Optional[str] = None
    wait_until: WaitUntilName = "networkidle"
    settle_ms: int = Field(default=500, ge=0, le=10000)
