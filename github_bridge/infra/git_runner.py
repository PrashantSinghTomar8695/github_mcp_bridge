from __future__ import annotations

import asyncio
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

from github_bridge.core.errors import ExternalServiceError
from github_bridge.core.safety import redact_secrets


@dataclass
class GitCommandResult:
    returncode: int
    stdout: str
    stderr: str


class GitRunner:
    """Safe async subprocess wrapper for Git commands (non-interactive, Windows-safe)."""

    @staticmethod
    def _run_sync(repo_path: Path, args: tuple[str, ...], timeout: int) -> GitCommandResult:
        env = os.environ.copy()
        env["GIT_TERMINAL_PROMPT"] = "0"
        try:
            cp = subprocess.run(
                ["git", "-C", str(repo_path), *args],
                text=True,
                capture_output=True,
                timeout=timeout,
                env=env,
                encoding="utf-8",
                errors="replace",
            )
            return GitCommandResult(returncode=cp.returncode, stdout=cp.stdout, stderr=cp.stderr)
        except subprocess.TimeoutExpired as exc:
            raise ExternalServiceError(
                f"Git command timed out after {timeout}s: git {' '.join(args)}",
                recovery="Verify network/remote reachability and retry.",
            ) from exc
        except FileNotFoundError as exc:
            raise ExternalServiceError(
                "Git executable was not found on PATH.",
                recovery="Install Git and ensure 'git' is available on PATH.",
            ) from exc

    async def run(
        self,
        repo_path: Path,
        *args: str,
        timeout: int = 120,
        check: bool = True,
    ) -> GitCommandResult:
        result = await asyncio.to_thread(self._run_sync, repo_path, args, timeout)
        if check and result.returncode != 0:
            raw_err = (result.stderr or result.stdout or "Git command failed").strip()
            raise ExternalServiceError(
                redact_secrets(raw_err),
                details={"returncode": result.returncode, "command": f"git {' '.join(args)}"},
            )
        return result
