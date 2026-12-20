from __future__ import annotations

import difflib
import re
import secrets
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlparse

from github_bridge.core.errors import (
    PathContainmentError,
    PreviewTokenError,
    SafetyViolationError,
    ValidationError,
)
from github_bridge.core.models import PreviewReceipt

_SECRET_PATTERNS = [
    re.compile(r"(https?://)[^/\s@]+@"),
    re.compile(r"\b(github_pat_[A-Za-z0-9_]+|ghp_[A-Za-z0-9]+|ghs_[A-Za-z0-9]+|gho_[A-Za-z0-9]+)\b"),
]

_COMMIT_SECRET_PATTERNS = [
    ("GitHub token", re.compile(r"\b(github_pat_[A-Za-z0-9_]{10,}|ghp_[A-Za-z0-9]{10,}|ghs_[A-Za-z0-9]{10,}|gho_[A-Za-z0-9]{10,})\b")),
    ("Private key", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
    ("API key", re.compile(r"\b(sk-[A-Za-z0-9_-]{20,}|AIza[0-9A-Za-z_-]{20,}|AKIA[0-9A-Z]{16})\b")),
]
_MAX_SAFE_FILE_BYTES = 5 * 1024 * 1024


def scan_commit_paths(repo_root: Path, paths: list[str]) -> list[str]:
    """Scan explicitly selected files for secrets, .env files, or large binaries (>5 MB)."""
    warnings: list[str] = []
    for item in paths:
        target = (repo_root / item).resolve()
        if not target.is_file():
            continue
        name = target.name.lower()
        if name == ".env" or (name.startswith(".env.") and name != ".env.example"):
            warnings.append(f"Sensitive env file selected: {item}")
        try:
            size = target.stat().st_size
        except OSError:
            continue
        if size > _MAX_SAFE_FILE_BYTES:
            warnings.append(f"Large file ({size / (1024 * 1024):.1f} MB > 5 MB): {item}")
            continue
        try:
            text = target.read_text(encoding="utf-8", errors="ignore")[:200_000]
        except OSError:
            continue
        for label, pattern in _COMMIT_SECRET_PATTERNS:
            if pattern.search(text):
                warnings.append(f"Potential {label} detected in {item}")
    return warnings


def redact_secrets(text: str) -> str:
    """Remove embedded URL credentials and GitHub token patterns from logs/errors."""
    if not text:
        return text
    out = _SECRET_PATTERNS[0].sub(r"\1[REDACTED]@", text)
    out = _SECRET_PATTERNS[1].sub("[REDACTED_TOKEN]", out)
    return out


def sanitize_remote_url(url: str) -> str:
    return _SECRET_PATTERNS[0].sub(r"\1[REDACTED]@", url)


def unified_diff(old: str, new: str, filename: str) -> str:
    return "".join(
        difflib.unified_diff(
            old.splitlines(True),
            new.splitlines(True),
            fromfile=f"a/{filename}",
            tofile=f"b/{filename}",
        )
    )


def validate_repo_name(repo: Optional[str], default_repo: str = "") -> str:
    value = (repo or default_repo).strip()
    if not re.fullmatch(r"[^/\s]+/[^/\s]+", value):
        raise ValidationError(
            "Repository must be supplied as owner/repo.",
            recovery="Provide a repository in 'owner/repo' format or configure GITHUB_DEFAULT_REPO.",
        )
    return value


def validate_username(username: str) -> str:
    cleaned = username.strip()
    if not re.fullmatch(r"[A-Za-z0-9-]{1,39}", cleaned):
        raise ValidationError("Invalid GitHub username.")
    return cleaned


def profile_repo_for(username: str) -> str:
    safe = validate_username(username)
    return f"{safe}/{safe}"


class PathGuard:
    """Enforces ALLOWED_REPO_ROOTS containment and blocks traversal attacks."""

    @staticmethod
    def is_within_roots(target: Path, allowed_roots: list[Path]) -> bool:
        if not allowed_roots:
            return True
        resolved = target.expanduser().resolve()
        return any(resolved == root or root in resolved.parents for root in allowed_roots)

    @classmethod
    def resolve_git_repo(cls, path: str, allowed_roots: list[Path]) -> Path:
        if not path or not path.strip():
            raise ValidationError("repo_path is required.")
        p = Path(path).expanduser().resolve()
        if allowed_roots and not cls.is_within_roots(p, allowed_roots):
            raise PathContainmentError(
                f"Path is outside ALLOWED_REPO_ROOTS: {p}",
                details={"path": str(p)},
                recovery="Select a repository inside ALLOWED_REPO_ROOTS or update roots in Settings.",
            )
        if not (p / ".git").exists() and not (p / ".git").is_file():
            raise ValidationError(
                f"Not a Git working tree: {p}",
                details={"path": str(p)},
                recovery="Provide a local directory that contains a .git folder or file.",
            )
        return p

    @classmethod
    def resolve_workspace_dir(cls, path: str, allowed_roots: list[Path]) -> Path:
        if not path or not path.strip():
            raise ValidationError("workspace_path is required.")
        p = Path(path).expanduser().resolve()
        if allowed_roots and not cls.is_within_roots(p, allowed_roots):
            raise PathContainmentError(
                f"Workspace path is outside ALLOWED_REPO_ROOTS: {p}",
                details={"path": str(p)},
                recovery="Select a directory inside ALLOWED_REPO_ROOTS or update roots in Settings.",
            )
        if not p.is_dir():
            raise ValidationError(
                "workspace_path must be an existing directory.",
                details={"path": str(p)},
            )
        return p

    @staticmethod
    def validate_repo_relative_paths(repo_root: Path, paths: list[str]) -> list[str]:
        if not paths:
            raise ValidationError("At least one explicit path is required.")
        cleaned: list[str] = []
        for item in paths:
            if not item or not item.strip():
                raise ValidationError("Empty path is not allowed.")
            if item.strip() in {".", "./", ".\\"}:
                raise SafetyViolationError(
                    "Implicit staging of '.' is blocked. Specify explicit file paths.",
                    recovery="Select individual files to stage rather than the entire directory.",
                )
            q = (repo_root / item).resolve()
            if q != repo_root and repo_root not in q.parents:
                raise SafetyViolationError(
                    f"Path escapes repository: {item}",
                    details={"item": item},
                )
            cleaned.append(item)
        return cleaned

    @staticmethod
    def validate_remote_url(url: str) -> str:
        cleaned = url.strip()
        if not cleaned or not (
            cleaned.startswith("https://")
            or cleaned.startswith("http://")
            or cleaned.startswith("git@")
            or cleaned.startswith("ssh://")
        ):
            raise ValidationError("Remote URL must start with https://, ssh://, or git@.")
        if re.search(r"https?://[^/\s@]+@", cleaned):
            raise SafetyViolationError(
                "Embedded credentials in remote URL are blocked.",
                recovery="Use a clean URL without username:token@ and authenticate via Git Credential Manager or SSH.",
            )
        return cleaned

    @staticmethod
    def validate_branch_name(branch: str) -> str:
        cleaned = branch.strip()
        if not cleaned or cleaned.startswith("-") or ".." in cleaned or not re.fullmatch(r"[A-Za-z0-9._/-]{1,120}", cleaned):
            raise ValidationError("Invalid Git branch name.")
        return cleaned

    @staticmethod
    def validate_screenshot_url(url: str) -> str:
        parsed = urlparse(url.strip())
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValidationError(
                "url must be an http(s) URL.",
                details={"url": url},
                recovery="Provide a full URL starting with http:// or https://.",
            )
        return url.strip()

    @staticmethod
    def resolve_screenshot_output(
        output_path: Optional[str],
        screenshot_dir: Path,
        *,
        enforce_containment: bool = True,
    ) -> Path:
        screenshot_dir.mkdir(parents=True, exist_ok=True)
        if not output_path:
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            suffix = secrets.token_hex(4)
            return (screenshot_dir / f"capture_{stamp}_{suffix}.png").resolve()

        candidate = Path(output_path).expanduser()
        if enforce_containment:
            if candidate.is_absolute():
                resolved = candidate.resolve()
            else:
                resolved = (screenshot_dir / candidate).resolve()
            root = screenshot_dir.resolve()
            if resolved != root and root not in resolved.parents:
                raise PathContainmentError(
                    f"Screenshot path must remain inside {root}",
                    details={"output_path": output_path},
                )
            resolved.parent.mkdir(parents=True, exist_ok=True)
            return resolved

        resolved = candidate.resolve()
        resolved.parent.mkdir(parents=True, exist_ok=True)
        return resolved


@dataclass
class _StoredPreview:
    action: str
    params: dict[str, Any]
    expires_at: datetime


class PreviewTokenStore:
    """In-memory single-use, payload-bound preview tokens for two-phase web mutations."""

    def __init__(self, ttl_seconds: int = 300) -> None:
        self._ttl_seconds = ttl_seconds
        self._lock = threading.RLock()
        self._tokens: dict[str, _StoredPreview] = {}

    def _evict_expired(self, now: datetime) -> None:
        expired = [tok for tok, item in self._tokens.items() if item.expires_at <= now]
        for tok in expired:
            self._tokens.pop(tok, None)

    def issue(self, action: str, params: dict[str, Any]) -> PreviewReceipt:
        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(seconds=self._ttl_seconds)
        token = secrets.token_urlsafe(32)
        with self._lock:
            self._evict_expired(now)
            self._tokens[token] = _StoredPreview(
                action=action,
                params=dict(params),
                expires_at=expires_at,
            )
        return PreviewReceipt(
            preview_token=token,
            action=action,
            expires_at=expires_at,
        )

    def consume(self, token: str, expected_action: str) -> dict[str, Any]:
        if not token or not token.strip():
            raise PreviewTokenError(
                "Missing preview_token. Preview the operation before executing.",
                recovery="Run preview first, review the diff/details, and confirm execution.",
            )
        now = datetime.now(timezone.utc)
        with self._lock:
            self._evict_expired(now)
            stored = self._tokens.pop(token, None)
        if stored is None:
            raise PreviewTokenError(
                "Preview token is invalid, expired, or already used.",
                recovery="Re-run preview to generate a fresh confirmation token.",
            )
        if stored.action != expected_action:
            raise PreviewTokenError(
                f"Preview token action mismatch (expected '{expected_action}', got '{stored.action}').",
                recovery="Re-run preview for the exact action you want to execute.",
            )
        return stored.params
