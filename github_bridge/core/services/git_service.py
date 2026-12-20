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
    GitBranchListResult,
    GitBranchPreview,
    GitBranchResult,
    GitCommitPreview,
    GitCommitResult,
    GitFileStatus,
    GitLogEntry,
    GitPullPreview,
    GitPullResult,
    GitPushPreview,
    GitPushResult,
    GitRemoteDetail,
    GitRemotePreview,
    GitRemoteResult,
    GitStashPreview,
    GitStashResult,
    GitStatusResult,
)
from github_bridge.core.safety import PathGuard, sanitize_remote_url, scan_commit_paths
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


def _parse_porcelain_z(porcelain_z: str) -> list[GitFileStatus]:
    files: list[GitFileStatus] = []
    tokens = porcelain_z.split("\0")
    i = 0
    while i < len(tokens):
        entry = tokens[i]
        i += 1
        if len(entry) < 4:
            continue
        idx, wt = entry[0], entry[1]
        path_part = entry[3:]
        if idx in {"R", "C"} or wt in {"R", "C"}:
            i += 1  # Skip original path token emitted after renames/copies in -z format.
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
        porcelain_z = (await self._runner.run(p, "status", "--porcelain=v1", "-z")).stdout
        remotes = (await self._runner.run(p, "remote", "-v")).stdout.strip()
        files = _parse_porcelain_z(porcelain_z)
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
        has_head = (await self._runner.run(p, "rev-parse", "--verify", "HEAD", check=False)).returncode == 0
        diff_args = ("diff", "HEAD", "--", *validated_paths) if has_head else ("diff", "--", *validated_paths)
        diff = (await self._runner.run(p, *diff_args)).stdout
        untracked = (
            await self._runner.run(
                p, "ls-files", "--others", "--exclude-standard", "--", *validated_paths
            )
        ).stdout.strip()
        safety_warnings = scan_commit_paths(p, validated_paths)
        return GitCommitPreview(
            dry_run=True,
            paths=validated_paths,
            tracked_diff=diff,
            untracked_paths=untracked,
            message=message,
            warning="Review staged scope. Untracked file contents are not included in this preview.",
            safety_warnings=safety_warnings,
        )

    async def execute_stage_and_commit(
        self, repo_path: str, paths: list[str], message: str
    ) -> GitCommitResult:
        preview = await self.preview_stage_and_commit(repo_path, paths, message)
        p = self._safe_repo(repo_path)
        await self._runner.run(p, "add", "--", *preview.paths)
        await self._runner.run(p, "commit", "-m", message, "--", *preview.paths)
        sha = (await self._runner.run(p, "rev-parse", "HEAD")).stdout.strip()
        branch = (await self._runner.run(p, "branch", "--show-current")).stdout.strip()
        summary = (await self._runner.run(p, "show", "--stat", "--oneline", "-1")).stdout
        return GitCommitResult(committed=True, commit_sha=sha, branch=branch, summary=summary)

    async def _branch_protection(self, repo_path: Path, remote: str, target: str) -> dict:
        protection: dict = {"checked": False, "result": "unknown"}
        remote_res = await self._runner.run(repo_path, "remote", "get-url", remote, check=False)
        if remote_res.returncode != 0:
            return protection
        url = remote_res.stdout.strip().rstrip("/")
        match = re.search(r"github\.com[:/]([^/]+/[^/\s]+?)(?:\.git)?$", url)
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

        sem = asyncio.Semaphore(8)

        async def _inspect(p: Path) -> DiscoveredRepo:
            async with sem:
                st_res = await self._runner.run(
                    p, "status", "--porcelain=v1", "--branch", check=False
                )
            lines = st_res.stdout.splitlines() if st_res.returncode == 0 else []
            branch = "(detached)"
            if lines and lines[0].startswith("## "):
                header = lines[0][3:].split("...", 1)[0].strip()
                if header.startswith("No commits yet on "):
                    branch = header.removeprefix("No commits yet on ").strip() or "(detached)"
                elif not header.startswith("HEAD"):
                    branch = header or "(detached)"
            clean = len(lines) <= 1 if lines else True
            key = str(p)
            fav = fav_by_path.get(key)
            return DiscoveredRepo(
                path=key,
                name=p.name,
                branch=branch,
                clean=clean,
                is_favorite=fav is not None,
                favorite_id=fav.id if fav else None,
                label=fav.label if fav else None,
            )

        return list(await asyncio.gather(*(_inspect(p) for p in all_paths[:100])))

    # ---------- Branches, Remotes, Log, File Diff & Safe Stash (#4, #11) ----------

    async def list_branches(self, repo_path: str) -> GitBranchListResult:
        p = self._safe_repo(repo_path)
        current = (await self._runner.run(p, "branch", "--show-current")).stdout.strip()
        raw = (await self._runner.run(p, "branch", "--format=%(refname:short)")).stdout
        branches = [line.strip() for line in raw.splitlines() if line.strip()]
        return GitBranchListResult(current=current, branches=branches)

    async def preview_checkout_branch(
        self, repo_path: str, branch: str, create: bool = False
    ) -> GitBranchPreview:
        p = self._safe_repo(repo_path)
        safe_branch = PathGuard.validate_branch_name(branch)
        st = (await self._runner.run(p, "status", "--porcelain=v1")).stdout.strip()
        if st:
            raise SafetyViolationError(
                "Working tree has uncommitted changes. Commit or stash before switching branches.",
                recovery="Use Safe Stash or commit selected files before switching branches.",
            )
        cmd = f"git checkout -b {safe_branch}" if create else f"git checkout {safe_branch}"
        return GitBranchPreview(
            path=str(p),
            branch=safe_branch,
            create=create,
            command=cmd,
            warning=f"{'Creates and switches' if create else 'Switches'} HEAD to branch '{safe_branch}'.",
        )

    async def execute_checkout_branch(
        self, repo_path: str, branch: str, create: bool = False
    ) -> GitBranchResult:
        preview = await self.preview_checkout_branch(repo_path, branch, create=create)
        p = Path(preview.path)
        args = ("checkout", "-b", preview.branch) if preview.create else ("checkout", preview.branch)
        await self._runner.run(p, *args)
        return GitBranchResult(branch=preview.branch, created=preview.create)

    async def preview_add_remote(self, repo_path: str, name: str, url: str) -> GitRemotePreview:
        p = self._safe_repo(repo_path)
        clean_name = name.strip()
        if not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", clean_name):
            raise ValidationError("Invalid remote name.")
        safe_url = PathGuard.validate_remote_url(url)
        existing = (await self._runner.run(p, "remote")).stdout.splitlines()
        action_verb = "set-url" if clean_name in existing else "add"
        return GitRemotePreview(
            path=str(p),
            name=clean_name,
            url=safe_url,
            command=f"git remote {action_verb} {clean_name} {safe_url}",
            warning=f"{'Updates existing' if action_verb == 'set-url' else 'Adds new'} remote '{clean_name}'.",
        )

    async def execute_add_remote(self, repo_path: str, name: str, url: str) -> GitRemoteResult:
        preview = await self.preview_add_remote(repo_path, name, url)
        p = Path(preview.path)
        existing = (await self._runner.run(p, "remote")).stdout.splitlines()
        verb = "set-url" if preview.name in existing else "add"
        await self._runner.run(p, "remote", verb, preview.name, preview.url)
        return GitRemoteResult(name=preview.name, url=preview.url)

    async def recent_log(self, repo_path: str, limit: int = 15) -> list[GitLogEntry]:
        p = self._safe_repo(repo_path)
        res = await self._runner.run(
            p,
            "log",
            f"-n{max(1, min(limit, 50))}",
            "--pretty=format:%H%x1f%h%x1f%s%x1f%an%x1f%ar",
            check=False,
        )
        if res.returncode != 0 or not res.stdout.strip():
            return []
        entries: list[GitLogEntry] = []
        for line in res.stdout.splitlines():
            parts = line.split("\x1f")
            if len(parts) == 5:
                entries.append(
                    GitLogEntry(
                        sha=parts[0],
                        short_sha=parts[1],
                        subject=parts[2],
                        author=parts[3],
                        date=parts[4],
                    )
                )
        return entries

    async def file_diff(self, repo_path: str, path: str) -> str:
        p = self._safe_repo(repo_path)
        safe = PathGuard.validate_repo_relative_paths(p, [path])[0]
        has_head = (await self._runner.run(p, "rev-parse", "--verify", "HEAD", check=False)).returncode == 0
        args = ("diff", "HEAD", "--", safe) if has_head else ("diff", "--", safe)
        diff = (await self._runner.run(p, *args)).stdout
        if diff:
            return diff
        target = (p / safe).resolve()
        if target.is_file():
            content = target.read_text(encoding="utf-8", errors="replace")[:4000]
            return f"--- /dev/null\n+++ b/{safe}\n" + "\n".join(f"+{ln}" for ln in content.splitlines())
        return ""

    async def commit_diff(self, repo_path: str, sha: str) -> str:
        p = self._safe_repo(repo_path)
        clean_sha = sha.strip()
        if not re.fullmatch(r"[0-9a-fA-F]{4,40}", clean_sha):
            raise ValidationError("Invalid commit SHA.")
        return (await self._runner.run(p, "show", "--stat", "--patch", "-1", clean_sha)).stdout[:20000]

    async def preview_stash(
        self, repo_path: str, action: Literal["push", "pop"], message: Optional[str] = None
    ) -> GitStashPreview:
        p = self._safe_repo(repo_path)
        if action == "push":
            msg = (message or "").strip()
            cmd = f'git stash push -u -m "{msg}"' if msg else "git stash push -u"
            warn = "Stashes tracked and untracked changes safely without deleting them."
        else:
            msg = None
            cmd = "git stash pop"
            warn = "Re-applies the latest stash onto your working tree."
        return GitStashPreview(path=str(p), action=action, message=msg, command=cmd, warning=warn)

    async def execute_stash(
        self, repo_path: str, action: Literal["push", "pop"], message: Optional[str] = None
    ) -> GitStashResult:
        preview = await self.preview_stash(repo_path, action, message=message)
        p = Path(preview.path)
        if preview.action == "push":
            args = ("stash", "push", "-u", "-m", preview.message) if preview.message else ("stash", "push", "-u")
        else:
            args = ("stash", "pop")
        res = await self._runner.run(p, *args)
        return GitStashResult(action=preview.action, stdout=(res.stdout or res.stderr).strip())
