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
