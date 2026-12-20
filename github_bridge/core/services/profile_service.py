from __future__ import annotations

import asyncio
import re
from pathlib import Path
from typing import Optional

from github_bridge.core.config import RuntimeConfigState
from github_bridge.core.errors import ValidationError
from github_bridge.core.models import ContextSynthesisResult, FuturisticProfileResult
from github_bridge.core.safety import PathGuard, profile_repo_for
from github_bridge.core.services.github_service import GitHubService

ALLOWED_STYLES = {"Cyber-Minimal", "Telemetry HUD", "Monochrome Glass"}
_SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "dist", "build", "__pycache__"}
_SIGNAL_FILENAMES = {
    "readme.md",
    "pyproject.toml",
    "package.json",
    "cargo.toml",
    "go.mod",
    "requirements.txt",
    "dockerfile",
}
_MARKED_BLOCK_RE = re.compile(r"<!-- BEGIN:([A-Z0-9_-]+) -->.*?<!-- END:\1 -->", re.S)


def _scan_workspace_sync(root: Path, max_files: int) -> tuple[list[dict[str, str]], list[str]]:
    candidates: list[dict[str, str]] = []
    lang_set: set[str] = set()
    for p in root.rglob("*"):
        if any(part in _SKIP_DIRS for part in p.parts) or not p.is_file():
            continue
        if p.suffix:
            lang_set.add(p.suffix.lower().lstrip("."))
        if len(candidates) < max_files and p.name.lower() in _SIGNAL_FILENAMES:
            try:
                candidates.append(
                    {
                        "file": str(p.relative_to(root)),
                        "excerpt": p.read_text(errors="replace")[:1800],
                    }
                )
            except OSError:
                pass
    return candidates, sorted(lang_set)


class ProfileSynthesisService:
    """Generates GitHub-safe README presets and performs LLM-free local workspace context inventory."""

    def __init__(self, config: RuntimeConfigState, github_service: GitHubService) -> None:
        self._config = config
        self._github = github_service

    async def synthesize_workspace_context(
        self,
        *,
        workspace_path: str,
        username: str,
        preserve_marked_blocks: bool = True,
        enforce_allowed_roots: bool = True,
    ) -> ContextSynthesisResult:
        allowed_roots = self._config.allowed_repo_roots if enforce_allowed_roots else []
        root = PathGuard.resolve_workspace_dir(workspace_path, allowed_roots)
        repo = profile_repo_for(username)

        candidates, languages = await asyncio.to_thread(
            _scan_workspace_sync, root, self._config.context_max_files
        )

        readme = ""
        if self._config.github_token:
            readme, _ = await self._github.get_file_contents(repo, "README.md")

        sections = [
            f"# {username}",
            "",
            "## Engineering focus",
            (
                "Production-minded engineering across Linux operations, automation, "
                "application support, and developer tooling."
            ),
            "",
            "## Selected workspace signals",
        ]
        sections += [
            f"- **{x['file']}** — project configuration or documentation detected."
            for x in candidates[:12]
        ]
        sections += [
            "",
            "## Technologies detected",
            ", ".join(languages[:24]) or "Add your primary stack here.",
            "",
            "## Current work",
            "Add concise links and outcomes for your active projects.",
            "",
        ]
        generated = "\n".join(sections)

        preserved_names: list[str] = []
        if preserve_marked_blocks and readme:
            matches = list(_MARKED_BLOCK_RE.finditer(readme))
            if matches:
                preserved_names = [m.group(1) for m in matches]
                generated += (
                    "\n## Preserved sections\n\n"
                    + "\n\n".join(m.group(0) for m in matches)
                    + "\n"
                )

        return ContextSynthesisResult(
            workspace=str(root),
            files_considered=len(candidates),
            context_files=[x["file"] for x in candidates],
            languages=languages[:24],
            preserved_block_names=preserved_names,
            suggested_readme=generated,
            note=(
                "This tool inventories local signals; pass the result through your IDE/chat model "
                "for prose synthesis, then preview and explicitly write."
            ),
        )

    @staticmethod
    def generate_futuristic_profile(
        *,
        username: str,
        style: str = "Telemetry HUD",
        headline: str = "Systems • Automation • Developer Tooling",
        projects: Optional[list[dict[str, str]]] = None,
        stack: Optional[list[str]] = None,
    ) -> FuturisticProfileResult:
        if style not in ALLOWED_STYLES:
            raise ValidationError(f"style must be one of {sorted(ALLOWED_STYLES)}")
        projects = projects or []
        stack = stack or ["Linux", "Python", "Bash", "Git", "CI/CD"]
        safe_user = re.sub(r"[^A-Za-z0-9_-]", "", username)
        if not safe_user:
            raise ValidationError("Invalid username.")

        if style == "Cyber-Minimal":
            banner = f"# {safe_user} // SYSTEMS ONLINE\n\n`{headline}`"
        elif style == "Monochrome Glass":
            banner = f"# {safe_user}\n\n> `{headline}`\n\n---"
        else:
            banner = (
                f"# ` {safe_user.upper()} `\n\n"
                f"```text\n╔══════════════════════════════════════════════╗\n"
                f"║  OPERATOR PROFILE :: {safe_user[:22].upper():<22}      ║\n"
                f"║  STATUS: ONLINE   •   DOMAIN: ENGINEERING   ║\n"
                f"╚══════════════════════════════════════════════╝\n```\n\n**{headline}**"
            )

        project_md = (
            "\n".join(
                f"- **[{p.get('name', 'Project')}]({p.get('url', '#')})** — "
                f"{p.get('description', 'Add a concise outcome.')}"
                for p in projects
            )
            or "- Add a project name, repository URL, and measurable outcome."
        )
        badges = " · ".join(f"`{x}`" for x in stack)
        content = f"""{banner}

<!-- BEGIN:ABOUT -->
## About
I build and support reliable systems, automate operational workflows, and turn practical engineering problems into maintainable tools.
<!-- END:ABOUT -->

## Stack
{badges}

## Featured projects
{project_md}

## Operating principles
- Reliability and observability before guesswork
- Explicit changes, reviewable diffs, and safe automation
- Reproducible environments and clear operational documentation

<!-- BEGIN:CONTACT -->
## Connect
- GitHub: https://github.com/{safe_user}
<!-- END:CONTACT -->
"""
        return FuturisticProfileResult(
            style=style,
            path="README.md",
            content=content,
            github_markdown_safe=True,
            notes=[
                "No JavaScript, embedded iframes, or remote scripts.",
                "Review all project URLs before publishing.",
                "Use github_profile_readme_preview before github_profile_readme_write.",
            ],
        )
