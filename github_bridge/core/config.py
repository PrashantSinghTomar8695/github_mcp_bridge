from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Literal, Optional

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class BridgeSettings(BaseSettings):
    """Environment-backed configuration for GitHub Bridge."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    github_token: str = Field(default="", alias="GITHUB_TOKEN")
    github_default_repo: str = Field(default="", alias="GITHUB_DEFAULT_REPO")
    github_api_url: str = Field(default="https://api.github.com", alias="GITHUB_API_URL")
    allowed_repo_roots: str = Field(default="", alias="ALLOWED_REPO_ROOTS")
    context_max_files: int = Field(default=80, alias="CONTEXT_MAX_FILES", ge=1, le=2000)

    web_host: str = Field(default="127.0.0.1", alias="WEB_HOST")
    web_port: int = Field(default=8765, alias="WEB_PORT", ge=1, le=65535)
    data_dir: str = Field(default="", alias="DATA_DIR")
    screenshot_dir: str = Field(default="", alias="SCREENSHOT_DIR")


class TokenStatus(BaseModel):
    configured: bool
    source: Literal["env", "session_override", "none"]
    token_hint: str


class PublicConfigSnapshot(BaseModel):
    github_api_url: str
    github_default_repo: str
    allowed_repo_roots: list[str]
    context_max_files: int
    data_dir: str
    screenshot_dir: str
    token_status: TokenStatus


def _classify_token_hint(token: str) -> str:
    if not token:
        return "not configured"
    if token.startswith("github_pat_"):
        return "github_pat_*** (fine-grained PAT)"
    if token.startswith("ghp_"):
        return "ghp_*** (classic PAT)"
    if token.startswith("ghs_"):
        return "ghs_*** (GitHub App installation token)"
    if token.startswith("gho_"):
        return "gho_*** (OAuth token)"
    return "configured (***)"


def _parse_roots_string(raw: str) -> list[str]:
    return [part.strip() for part in raw.split(";") if part.strip()]


class RuntimeConfigState:
    """Thread-safe runtime settings holder with safe in-memory session overrides."""

    def __init__(self, settings: Optional[BridgeSettings] = None) -> None:
        self._lock = threading.RLock()
        self._settings = settings or BridgeSettings()
        self._token_override: Optional[str] = None
        self._default_repo_override: Optional[str] = None
        self._allowed_roots_override: Optional[list[str]] = None
        self._context_max_files_override: Optional[int] = None

    @property
    def settings(self) -> BridgeSettings:
        return self._settings

    @property
    def github_api_url(self) -> str:
        return self._settings.github_api_url.rstrip("/")

    @property
    def github_token(self) -> str:
        with self._lock:
            if self._token_override is not None:
                return self._token_override
            return self._settings.github_token

    @property
    def github_default_repo(self) -> str:
        with self._lock:
            if self._default_repo_override is not None:
                return self._default_repo_override
            return self._settings.github_default_repo

    @property
    def allowed_repo_roots_raw(self) -> list[str]:
        with self._lock:
            if self._allowed_roots_override is not None:
                return list(self._allowed_roots_override)
            return _parse_roots_string(self._settings.allowed_repo_roots)

    @property
    def allowed_repo_roots(self) -> list[Path]:
        return [Path(x).expanduser().resolve() for x in self.allowed_repo_roots_raw]

    @property
    def context_max_files(self) -> int:
        with self._lock:
            if self._context_max_files_override is not None:
                return self._context_max_files_override
            return self._settings.context_max_files

    @property
    def data_dir(self) -> Path:
        raw = self._settings.data_dir.strip()
        if raw:
            return Path(raw).expanduser().resolve()
        return (Path.home() / ".github_bridge").resolve()

    @property
    def screenshot_dir(self) -> Path:
        raw = self._settings.screenshot_dir.strip()
        if raw:
            return Path(raw).expanduser().resolve()
        return (self.data_dir / "screenshots").resolve()

    def token_status(self) -> TokenStatus:
        with self._lock:
            if self._token_override:
                return TokenStatus(
                    configured=True,
                    source="session_override",
                    token_hint=_classify_token_hint(self._token_override),
                )
            if self._settings.github_token:
                return TokenStatus(
                    configured=True,
                    source="env",
                    token_hint=_classify_token_hint(self._settings.github_token),
                )
            return TokenStatus(configured=False, source="none", token_hint="not configured")

    def snapshot(self) -> PublicConfigSnapshot:
        return PublicConfigSnapshot(
            github_api_url=self.github_api_url,
            github_default_repo=self.github_default_repo,
            allowed_repo_roots=self.allowed_repo_roots_raw,
            context_max_files=self.context_max_files,
            data_dir=str(self.data_dir),
            screenshot_dir=str(self.screenshot_dir),
            token_status=self.token_status(),
        )

    def update(
        self,
        *,
        github_default_repo: Optional[str] = None,
        allowed_repo_roots: Optional[list[str]] = None,
        context_max_files: Optional[int] = None,
        session_github_token: Optional[str] = None,
        clear_session_token: bool = False,
    ) -> PublicConfigSnapshot:
        with self._lock:
            if github_default_repo is not None:
                self._default_repo_override = github_default_repo.strip()
            if allowed_repo_roots is not None:
                self._allowed_roots_override = [r.strip() for r in allowed_repo_roots if r.strip()]
            if context_max_files is not None:
                self._context_max_files_override = max(1, min(context_max_files, 2000))
            if clear_session_token:
                self._token_override = None
            elif session_github_token is not None and session_github_token.strip():
                self._token_override = session_github_token.strip()
        return self.snapshot()

    def save_to_dotenv(self, env_path: Optional[Path] = None) -> Path:
        """Persist current runtime settings into local .env (POSIX mode 0600)."""
        target = (env_path or (Path.cwd() / ".env")).resolve()
        with self._lock:
            updates = {
                "GITHUB_TOKEN": self.github_token,
                "GITHUB_DEFAULT_REPO": self.github_default_repo,
                "ALLOWED_REPO_ROOTS": ";".join(self.allowed_repo_roots_raw),
                "CONTEXT_MAX_FILES": str(self.context_max_files),
            }
        existing_lines = target.read_text(encoding="utf-8").splitlines() if target.is_file() else []
        seen: set[str] = set()
        new_lines: list[str] = []
        for line in existing_lines:
            stripped = line.strip()
            if stripped and not stripped.startswith("#") and "=" in stripped:
                key = stripped.split("=", 1)[0].strip()
                if key in updates:
                    new_lines.append(f"{key}={updates[key]}")
                    seen.add(key)
                    continue
            new_lines.append(line)
        for key, val in updates.items():
            if key not in seen:
                new_lines.append(f"{key}={val}")
        target.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
        try:
            os.chmod(target, 0o600)
        except OSError:
            pass
        return target
