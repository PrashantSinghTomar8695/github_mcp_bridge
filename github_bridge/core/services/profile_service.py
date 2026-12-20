from __future__ import annotations

import asyncio
import html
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

    @staticmethod
    def render_banner_svg(
        *,
        username: str,
        display_name: str,
        subtitle: str = "SYSTEMS & EDGE COMPUTE  •  LOCAL-FIRST  •  FULL-STACK",
        pills: Optional[list[str]] = None,
        accent: str = "#22D3EE",
        secondary: str = "#6366F1",
        status_text: str = "SYSTEMS ONLINE",
        animated: bool = True,
    ) -> str:
        """Render a GitHub-safe Telemetry HUD SVG banner with strict XML escaping."""
        safe_user = html.escape((username or "OPERATOR").upper()[:32])
        safe_name = html.escape((display_name or username or "DEVELOPER").upper()[:34])
        safe_sub = html.escape(subtitle[:84])
        safe_status = html.escape(status_text[:24])
        hex_re = re.compile(r"^#[0-9A-Fa-f]{6}$")
        c1 = accent if hex_re.match(accent) else "#22D3EE"
        c2 = secondary if hex_re.match(secondary) else "#6366F1"
        pill_list = [p.strip()[:26] for p in (pills or ["PYTHON · TS", "FASTAPI · REACT", "MCP · GIT", "PLAYWRIGHT"]) if p.strip()][:4]

        pill_svg_parts: list[str] = []
        x_cursor = 0
        for idx, text in enumerate(pill_list):
            w = max(116, min(200, len(text) * 8 + 28))
            stroke = c1 if idx % 2 == 0 else c2
            pill_svg_parts.append(
                f'<rect x="{x_cursor}" y="0" width="{w}" height="28" rx="6" fill="#0F172A" stroke="{stroke}" stroke-opacity="0.45"/>'
                f'<text x="{x_cursor + w // 2}" y="18.5" text-anchor="middle" class="mono" font-size="11.5" font-weight="600" fill="#E2E8F0">{html.escape(text)}</text>'
            )
            x_cursor += w + 12
        pills_markup = "\n      ".join(pill_svg_parts)
        anim_css = (
            ".scanline{animation:scan 6.5s linear infinite;}"
            ".pulse-dot{animation:pulse 2.2s ease-in-out infinite;}"
            ".ring-spin{transform-origin:990px 168px;animation:spin 28s linear infinite;}"
            ".ring-rev{transform-origin:990px 168px;animation:spinRev 20s linear infinite;}"
            "@keyframes scan{0%{transform:translateY(-40px)}100%{transform:translateY(340px)}}"
            "@keyframes pulse{0%,100%{opacity:1}50%{opacity:.32}}"
            "@keyframes spin{from{transform:rotate(0deg)}to{transform:rotate(360deg)}}"
            "@keyframes spinRev{from{transform:rotate(360deg)}to{transform:rotate(0deg)}}"
            if animated
            else ""
        )
        return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 320" width="1200" height="320" role="img" aria-label="{safe_name} Telemetry HUD Banner">
  <defs>
    <linearGradient id="bgGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#050811"/>
      <stop offset="50%" stop-color="#0A1020"/>
      <stop offset="100%" stop-color="#060B16"/>
    </linearGradient>
    <radialGradient id="g1" cx="22%" cy="45%" r="55%">
      <stop offset="0%" stop-color="{c1}" stop-opacity="0.18"/>
      <stop offset="100%" stop-color="#050811" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="g2" cx="84%" cy="50%" r="42%">
      <stop offset="0%" stop-color="{c2}" stop-opacity="0.22"/>
      <stop offset="100%" stop-color="#050811" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="nameGrad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#F8FAFC"/>
      <stop offset="100%" stop-color="{c1}"/>
    </linearGradient>
    <linearGradient id="accentLine" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{c1}" stop-opacity="0.95"/>
      <stop offset="65%" stop-color="{c2}" stop-opacity="0.7"/>
      <stop offset="100%" stop-color="{c1}" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="scanGrad" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="{c1}" stop-opacity="0"/>
      <stop offset="50%" stop-color="{c1}" stop-opacity="0.2"/>
      <stop offset="100%" stop-color="{c1}" stop-opacity="0"/>
    </linearGradient>
    <pattern id="grid" width="36" height="36" patternUnits="userSpaceOnUse">
      <path d="M 36 0 L 0 0 0 36" fill="none" stroke="#1E293B" stroke-width="0.7" stroke-opacity="0.45"/>
    </pattern>
    <clipPath id="cardClip"><rect x="8" y="8" width="1184" height="304" rx="18"/></clipPath>
    <style>
      .mono{{font-family:'JetBrains Mono','Cascadia Code',ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;}}
      .sans{{font-family:'Segoe UI',-apple-system,BlinkMacSystemFont,Inter,Roboto,sans-serif;}}
      {anim_css}
    </style>
  </defs>
  <g clip-path="url(#cardClip)">
    <rect x="8" y="8" width="1184" height="304" rx="18" fill="url(#bgGrad)"/>
    <rect x="8" y="8" width="1184" height="304" fill="url(#grid)"/>
    <rect x="8" y="8" width="1184" height="304" fill="url(#g1)"/>
    <rect x="8" y="8" width="1184" height="304" fill="url(#g2)"/>
    <rect class="scanline" x="8" y="0" width="1184" height="34" fill="url(#scanGrad)"/>
    <rect x="8" y="8" width="1184" height="44" fill="#080D19" fill-opacity="0.72"/>
    <line x1="8" y1="52" x2="1192" y2="52" stroke="#1E293B" stroke-width="1"/>
    <text x="42" y="35" class="mono" font-size="12.5" font-weight="600" fill="#64748B" letter-spacing="2">SYS.NODE // <tspan fill="{c1}">{safe_user}</tspan></text>
    <circle cx="944" cy="30" r="4.5" fill="#10B981" class="pulse-dot"/>
    <text x="958" y="35" class="mono" font-size="12" font-weight="600" fill="#10B981" letter-spacing="1.6">{safe_status}</text>
    <path d="M 32 76 L 32 64 L 54 64" fill="none" stroke="{c1}" stroke-width="2" stroke-opacity="0.8"/>
    <path d="M 32 282 L 32 294 L 54 294" fill="none" stroke="{c1}" stroke-width="2" stroke-opacity="0.8"/>
    <path d="M 1168 76 L 1168 64 L 1146 64" fill="none" stroke="{c2}" stroke-width="2" stroke-opacity="0.8"/>
    <path d="M 1168 282 L 1168 294 L 1146 294" fill="none" stroke="{c2}" stroke-width="2" stroke-opacity="0.8"/>
    <text x="54" y="102" class="mono" font-size="12" font-weight="600" fill="{c1}" letter-spacing="3.2">&gt; OPERATOR_PROFILE.INIT()</text>
    <text x="52" y="156" class="sans" font-size="46" font-weight="800" fill="url(#nameGrad)" letter-spacing="1.2">{safe_name}</text>
    <rect x="54" y="174" width="710" height="2" fill="url(#accentLine)"/>
    <text x="54" y="206" class="mono" font-size="13.5" font-weight="500" fill="#CBD5E1" letter-spacing="1.2">{safe_sub}</text>
    <g transform="translate(54, 228)">
      {pills_markup}
    </g>
    <g>
      <circle cx="990" cy="168" r="96" fill="none" stroke="#1E293B" stroke-width="1"/>
      <circle cx="990" cy="168" r="78" fill="none" stroke="{c1}" stroke-width="1.4" stroke-opacity="0.45" stroke-dasharray="18 10 6 10" class="ring-spin"/>
      <circle cx="990" cy="168" r="56" fill="none" stroke="{c2}" stroke-width="1.6" stroke-opacity="0.55" stroke-dasharray="28 14" class="ring-rev"/>
      <circle cx="990" cy="168" r="34" fill="#0B1324" stroke="{c1}" stroke-width="1.2" stroke-opacity="0.65"/>
      <rect x="971" y="160" width="5" height="20" rx="2" fill="{c1}"/>
      <rect x="979" y="152" width="5" height="28" rx="2" fill="{c1}"/>
      <rect x="987" y="146" width="5" height="34" rx="2" fill="{c2}"/>
      <rect x="995" y="154" width="5" height="26" rx="2" fill="{c1}"/>
      <rect x="1003" y="162" width="5" height="18" rx="2" fill="#10B981"/>
      <text x="990" y="290" text-anchor="middle" class="mono" font-size="10.5" fill="#64748B" letter-spacing="2">TELEMETRY CORE</text>
    </g>
  </g>
  <rect x="8" y="8" width="1184" height="304" rx="18" fill="none" stroke="#1E293B" stroke-width="1.5"/>
</svg>"""
