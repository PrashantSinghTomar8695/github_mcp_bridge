from __future__ import annotations

import asyncio
import os
import re
from pathlib import Path
from typing import Literal, Optional

from github_bridge.core.config import RuntimeConfigState
from github_bridge.core.errors import SafetyViolationError, ValidationError
from github_bridge.core.models import (
    DiscoveredRepo,
    FavoriteRepo,
    GitAuthStatusResult,
    GitCommitPreview,
    GitCommitResult,
    GitFileStatus,
    GitPullPreview,
    GitPullResult,
    GitPushPreview,
    GitPushResult,
    GitRemoteDetail,
    GitStatusResult,
)
from github_bridge.core.safety import PathGuard, sanitize_remote_url
from github_bridge.core.services.github_service import GitHubService
from github_bridge.infra.git_runner import GitRunner

_DISCOVER_SKIP = {
    ".venv",
    "venv",
    "node_modules",
    "dist",
    "build",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    "target",
}
_PROTECTED_BRANCH_NAMES = {"main", "master"}


def _parse_porcelain_files(porcelain_output: str) -> list[GitFileStatus]:
    files: list[GitFileStatus] = []
    for raw_line in porcelain_output.splitlines():
        if not raw_line or raw_line.startswith("## "):
            continue
        if len(raw_line) < 4:
            continue
        idx = raw_line[0]
        wt = raw_line[1]
        path_part = raw_line[3:].strip()
        if " -> " in path_part:
            path_part = path_part.split(" -> ", 1)[1].strip()
        if path_part.startswith('"') and path_part.endswith('"'):
            path_part = path_part[1:-1]
        files.append(
            GitFileStatus(
                path=path_part,
                index_status=idx,
                worktree_status=wt,
                untracked=(idx == "?" and wt == "?"),
            )
        )
    return files


def _scan_git_dirs_sync(roots: list[Path], max_depth: int) -> list[Path]:
    found: list[Path] = []
    seen: set[Path] = set()
    for root in roots:
        if not root.is_dir():
            continue
        root_depth = len(root.parts)
        for current, dirnames, _ in os.walk(root):
            curr_path = Path(current)
            if (curr_path / ".git").exists():
                resolved = curr_path.resolve()
                if resolved not in seen:
                    seen.add(resolved)
                    found.append(resolved)
                dirnames[:] = []
                continue
            depth = len(curr_path.parts) - root_depth
            if depth >= max_depth:
                dirnames[:] = []
                continue
            dirnames[:] = [d for d in dirnames if d not in _DISCOVER_SKIP and not d.startswith(".")]
    return sorted(found, key=lambda x: str(x).lower())


class GitService:
    """Safe local Git operations and bounded repository discovery."""

    def __init__(
        self,
        config: RuntimeConfigState,
        runner: GitRunner,
        github_service: Optional[GitHubService] = None,
    ) -> None:
        self._config = config
        self._runner = runner
        self._github = github_service

    def _safe_repo(self, repo_path: str) -> Path:
        return PathGuard.resolve_git_repo(repo_path, self._config.allowed_repo_roots)

    async def status(self, repo_path: str) -> GitStatusResult:
        p = self._safe_repo(repo_path)
        branch = (await self._runner.run(p, "branch", "--show-current")).stdout.strip()
        raw_status = (await self._runner.run(p, "status", "--porcelain=v1", "--branch")).stdout.strip()
        remotes = (await self._runner.run(p, "remote", "-v")).stdout.strip()
        files = _parse_porcelain_files(raw_status)
        clean = len(raw_status.splitlines()) <= 1 if raw_status else True
        return GitStatusResult(
            path=str(p),
            branch=branch,
            status=raw_status,
            remotes=remotes,
            clean=clean,
            files=files,
        )

    async def auth_status(self, repo_path: str) -> GitAuthStatusResult:
        p = self._safe_repo(repo_path)
        remotes = (await self._runner.run(p, "remote")).stdout.splitlines()
        details: list[GitRemoteDetail] = []
        for name in remotes:
            if not name.strip():
                continue
            url = (await self._runner.run(p, "remote", "get-url", name)).stdout.strip()
            sanitized = sanitize_remote_url(url)
            transport: Literal["ssh", "https"] = (
                "ssh" if url.startswith("git@") or url.startswith("ssh://") else "https"
            )
            details.append(GitRemoteDetail(name=name, url=sanitized, transport=transport))
        helper_res = await self._runner.run(p, "config", "--get", "credential.helper", check=False)
        helper = helper_res.stdout.strip() if helper_res.returncode == 0 else ""
        return GitAuthStatusResult(
            remotes=details,
            credential_helper_configured=bool(helper),
            note="This reports configuration only; it does not reveal or validate stored credentials.",
        )

    async def preview_pull(
        self,
        repo_path: str,
        remote: str = "origin",
        branch: Optional[str] = None,
        strategy: str = "ff-only",
    ) -> GitPullPreview:
        p = self._safe_repo(repo_path)
        if strategy not in {"ff-only", "rebase"}:
            raise ValidationError("strategy must be ff-only or rebase.")
        current = (await self._runner.run(p, "branch", "--show-current")).stdout.strip()
        target = (branch or current).strip()
        if not target:
            raise ValidationError("Detached HEAD: specify a branch.")
        flag = "--rebase" if strategy == "rebase" else "--ff-only"
        return GitPullPreview(
            dry_run=True,
            path=str(p),
            remote=remote,
            branch=target,
            strategy=strategy,  # type: ignore[arg-type]
            command=f"git pull {flag} {remote} {target}",
        )

    async def execute_pull(
        self,
        repo_path: str,
        remote: str = "origin",
        branch: Optional[str] = None,
        strategy: str = "ff-only",
    ) -> GitPullResult:
        preview = await self.preview_pull(repo_path, remote=remote, branch=branch, strategy=strategy)
        p = Path(preview.path)
        flag = "--rebase" if preview.strategy == "rebase" else "--ff-only"
        try:
            cp = await self._runner.run(p, "pull", flag, preview.remote, preview.branch, timeout=300)
            st = (await self._runner.run(p, "status", "--short", "--branch")).stdout
            return GitPullResult(pulled=True, stdout=cp.stdout, status=st)
        except Exception as exc:
            dirty = (await self._runner.run(p, "status", "--porcelain=v1", check=False)).stdout
            return GitPullResult(
                pulled=False,
                error=str(exc),
                conflict_or_dirty_state=dirty,
                recovery=(
                    "Resolve conflicts, then git add resolved files and git rebase --continue "
                    "(or --abort). Do not blindly retry."
                ),
            )

    async def preview_stage_and_commit(
        self, repo_path: str, paths: list[str], message: str
    ) -> GitCommitPreview:
        if not paths or not message.strip():
            raise ValidationError("Explicit paths and a non-empty commit message are required.")
        p = self._safe_repo(repo_path)
        validated_paths = PathGuard.validate_repo_relative_paths(p, paths)
        diff = (await self._runner.run(p, "diff", "--", *validated_paths)).stdout
        untracked = (
            await self._runner.run(
                p, "ls-files", "--others", "--exclude-standard", "--", *validated_paths
            )
        ).stdout.strip()
        return GitCommitPreview(
            dry_run=True,
            paths=validated_paths,
            tracked_diff=diff,
            untracked_paths=untracked,
            message=message,
            warning="Review staged scope. Untracked file contents are not included in this preview.",
        )

    async def execute_stage_and_commit(
        self, repo_path: str, paths: list[str], message: str
    ) -> GitCommitResult:
        preview = await self.preview_stage_and_commit(repo_path, paths, message)
        p = self._safe_repo(repo_path)
        await self._runner.run(p, "add", "--", *preview.paths)
        await self._runner.run(p, "commit", "-m", message)
        sha = (await self._runner.run(p, "rev-parse", "HEAD")).stdout.strip()
        branch = (await self._runner.run(p, "branch", "--show-current")).stdout.strip()
        summary = (await self._runner.run(p, "show", "--stat", "--oneline", "-1")).stdout
        return GitCommitResult(committed=True, commit_sha=sha, branch=branch, summary=summary)

    async def _branch_protection(self, repo_path: Path, remote: str, target: str) -> dict:
        protection: dict = {"checked": False, "result": "unknown"}
        remote_res = await self._runner.run(repo_path, "remote", "get-url", remote, check=False)
        if remote_res.returncode != 0:
            return protection
        url = remote_res.stdout.strip()
        match = re.search(r"github\.com[:/]([^/]+/[^/.]+)", url)
        if match and self._github and self._config.github_token:
            return await self._github.check_branch_protection(match.group(1), target)
        return protection

    async def preview_push(
        self,
        repo_path: str,
        remote: str = "origin",
        branch: Optional[str] = None,
        allow_main_push: bool = False,
    ) -> GitPushPreview:
        p = self._safe_repo(repo_path)
        current = (await self._runner.run(p, "branch", "--show-current")).stdout.strip()
        target = (branch or current).strip()
        if not target:
            raise ValidationError("Detached HEAD: specify a branch.")
        is_protected_name = target.lower() in _PROTECTED_BRANCH_NAMES
        if is_protected_name and not allow_main_push:
            raise SafetyViolationError(
                "Push to main/master blocked. Set allow_main_push=true after reviewing branch protection.",
                details={"branch": target, "remote": remote},
                recovery="Enable 'Allow push to main/master' only after confirming branch protection rules.",
            )
        protection = await self._branch_protection(p, remote, target)
        preview = await self._runner.run(p, "push", "--dry-run", remote, f"HEAD:refs/heads/{target}")
        return GitPushPreview(
            dry_run=True,
            remote=remote,
            branch=target,
            is_protected_name=is_protected_name,
            allow_main_push=allow_main_push,
            branch_protection=protection,
            dry_run_output=preview.stderr or preview.stdout,
            warning="No force push is supported. Re-run with dry_run=false and confirm=true.",
        )

    async def execute_push(
        self,
        repo_path: str,
        remote: str = "origin",
        branch: Optional[str] = None,
        allow_main_push: bool = False,
    ) -> GitPushResult:
        preview = await self.preview_push(
            repo_path, remote=remote, branch=branch, allow_main_push=allow_main_push
        )
        p = self._safe_repo(repo_path)
        cp = await self._runner.run(
            p, "push", preview.remote, f"HEAD:refs/heads/{preview.branch}", timeout=300
        )
        sha = (await self._runner.run(p, "rev-parse", "HEAD")).stdout.strip()
        return GitPushResult(
            pushed=True,
            remote=preview.remote,
            branch=preview.branch,
            commit_sha=sha,
            stdout=cp.stdout,
            stderr=cp.stderr,
            branch_protection=preview.branch_protection,
        )

    async def discover_repositories(
        self, favorites: list[FavoriteRepo], max_depth: int = 3
    ) -> list[DiscoveredRepo]:
        roots = self._config.allowed_repo_roots
        fav_by_path: dict[str, FavoriteRepo] = {
            str(Path(f.path).expanduser().resolve()): f for f in favorites
        }
        discovered_paths = await asyncio.to_thread(_scan_git_dirs_sync, roots, max_depth)

        all_paths: list[Path] = []
        seen: set[str] = set()
        for fav_path in fav_by_path:
            p = Path(fav_path)
            if p.is_dir() and (p / ".git").exists() and PathGuard.is_within_roots(p, roots):
                all_paths.append(p)
                seen.add(fav_path)
        for p in discovered_paths:
            key = str(p)
            if key not in seen:
                all_paths.append(p)
                seen.add(key)

        results: list[DiscoveredRepo] = []
        for p in all_paths[:100]:
            br_res = await self._runner.run(p, "branch", "--show-current", check=False)
            st_res = await self._runner.run(p, "status", "--porcelain=v1", check=False)
            branch = br_res.stdout.strip() if br_res.returncode == 0 else "(detached)"
            clean = not bool(st_res.stdout.strip()) if st_res.returncode == 0 else True
            key = str(p)
            fav = fav_by_path.get(key)
            results.append(
                DiscoveredRepo(
                    path=key,
                    name=p.name,
                    branch=branch or "(detached)",
                    clean=clean,
                    is_favorite=fav is not None,
                    favorite_id=fav.id if fav else None,
                    label=fav.label if fav else None,
                )
            )
        return results
