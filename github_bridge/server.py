from __future__ import annotations

from typing import Any, Coroutine, Optional, TypeVar

from dotenv import load_dotenv
from fastmcp import FastMCP

from github_bridge.core.container import BridgeContainer, build_container
from github_bridge.core.errors import BridgeError

load_dotenv()
mcp = FastMCP("github-bridge")

_container: Optional[BridgeContainer] = None
T = TypeVar("T")


def get_container() -> BridgeContainer:
    global _container
    if _container is None:
        _container = build_container()
    return _container


def set_container(container: Optional[BridgeContainer]) -> None:
    """Allow tests to inject a mock-backed container cleanly."""
    global _container
    _container = container


async def _translate_errors(coro: Coroutine[Any, Any, T]) -> T:
    try:
        return await coro
    except BridgeError as exc:
        if exc.is_value_error:
            raise ValueError(exc.message) from exc
        raise RuntimeError(exc.message) from exc


@mcp.tool()
async def github_auth_status() -> dict:
    """Inspect authenticated GitHub identity and token permission metadata without exposing the token."""
    res = await _translate_errors(get_container().github_service.auth_status())
    return {
        "authenticated": res.authenticated,
        "login": res.login,
        "name": res.name,
        "profile_url": res.profile_url,
        "token_type": res.token_type,
        "permissions_note": res.permissions_note,
        "rate_limit": res.rate_limit,
    }


@mcp.tool()
async def github_validate_repository(repository: str) -> dict:
    """Validate access to owner/repo and report visibility, default branch, and permissions."""
    res = await _translate_errors(get_container().github_service.validate_repository(repository))
    return res.model_dump()


@mcp.tool()
async def github_update_profile(
    bio: Optional[str] = None,
    name: Optional[str] = None,
    location: Optional[str] = None,
    blog: Optional[str] = None,
    company: Optional[str] = None,
    dry_run: bool = True,
    confirm: bool = False,
) -> dict:
    """Preview or update public GitHub profile fields. Writes require dry_run=false and confirm=true."""
    svc = get_container().github_service
    preview = await _translate_errors(
        svc.preview_profile_update(
            bio=bio, name=name, location=location, blog=blog, company=company
        )
    )
    if dry_run or not confirm:
        return {
            "dry_run": True,
            "would_update": preview.would_update,
            "current": preview.current,
            "warning": preview.warning,
        }
    res = await _translate_errors(svc.execute_profile_update(preview.would_update))
    return {"updated": res.updated, "profile_url": res.profile_url}


@mcp.tool()
async def github_profile_readme_preview(
    username: str, new_content: str, branch: Optional[str] = None
) -> dict:
    """Show a unified diff for the profile README; does not write."""
    res = await _translate_errors(
        get_container().github_service.preview_profile_readme(
            username=username, new_content=new_content, branch=branch, for_write=False
        )
    )
    return {
        "repository": res.repository,
        "path": res.path,
        "exists": res.exists,
        "diff": res.diff,
        "new_content": res.new_content,
    }


@mcp.tool()
async def github_profile_readme_write(
    username: str,
    new_content: str,
    message: str = "Update profile README",
    branch: Optional[str] = None,
    dry_run: bool = True,
    confirm: bool = False,
) -> dict:
    """Create/update username/username README. Preview by default; writes require dry_run=false and confirm=true."""
    svc = get_container().github_service
    preview = await _translate_errors(
        svc.preview_profile_readme(
            username=username, new_content=new_content, branch=branch, for_write=True
        )
    )
    if dry_run or not confirm:
        return {
            "dry_run": True,
            "repository": preview.repository,
            "path": preview.path,
            "diff": preview.diff,
            "warning": preview.warning,
        }
    res = await _translate_errors(
        svc.execute_profile_readme_write(
            username=username, new_content=new_content, message=message, branch=branch
        )
    )
    return {
        "updated": res.updated,
        "repository": res.repository,
        "path": res.path,
        "commit_sha": res.commit_sha,
        "commit_url": res.commit_url,
        "profile_url": res.profile_url,
    }


@mcp.tool()
async def profile_context_synthesis(
    workspace_path: str, username: str, preserve_marked_blocks: bool = True
) -> dict:
    """Collect safe project context and return a suggested profile README; no LLM call and no file/network writes.
    Existing <!-- BEGIN:NAME --> ... <!-- END:NAME --> blocks are preserved from the current profile README.
    """
    res = await _translate_errors(
        get_container().profile_service.synthesize_workspace_context(
            workspace_path=workspace_path,
            username=username,
            preserve_marked_blocks=preserve_marked_blocks,
            enforce_allowed_roots=True,
        )
    )
    return {
        "workspace": res.workspace,
        "files_considered": res.files_considered,
        "context_files": res.context_files,
        "suggested_readme": res.suggested_readme,
        "note": res.note,
    }


@mcp.tool()
def generate_futuristic_profile(
    username: str,
    style: str = "Telemetry HUD",
    headline: str = "Systems • Automation • Developer Tooling",
    projects: Optional[list[dict[str, str]]] = None,
    stack: Optional[list[str]] = None,
) -> dict:
    """Generate GitHub-safe Markdown profile README using Cyber-Minimal, Telemetry HUD, or Monochrome Glass."""
    try:
        res = get_container().profile_service.generate_futuristic_profile(
            username=username, style=style, headline=headline, projects=projects, stack=stack
        )
        return res.model_dump()
    except BridgeError as exc:
        if exc.is_value_error:
            raise ValueError(exc.message) from exc
        raise RuntimeError(exc.message) from exc


@mcp.tool()
async def git_status(repo_path: str) -> dict:
    """Return local Git branch, upstream, remotes, and porcelain status."""
    res = await _translate_errors(get_container().git_service.status(repo_path))
    return {
        "path": res.path,
        "branch": res.branch,
        "status": res.status,
        "remotes": res.remotes,
        "clean": res.clean,
    }


@mcp.tool()
async def git_auth_status(repo_path: str) -> dict:
    """Inspect local Git remote and credential-helper configuration without printing credentials."""
    res = await _translate_errors(get_container().git_service.auth_status(repo_path))
    return res.model_dump()


@mcp.tool()
async def git_pull(
    repo_path: str,
    remote: str = "origin",
    branch: Optional[str] = None,
    strategy: str = "ff-only",
    dry_run: bool = True,
    confirm: bool = False,
) -> dict:
    """Preview or pull. strategy is ff-only or rebase; actual pull requires dry_run=false and confirm=true."""
    svc = get_container().git_service
    if dry_run or not confirm:
        preview = await _translate_errors(
            svc.preview_pull(repo_path, remote=remote, branch=branch, strategy=strategy)
        )
        return {
            "dry_run": True,
            "path": preview.path,
            "remote": preview.remote,
            "branch": preview.branch,
            "strategy": preview.strategy,
            "command": preview.command,
        }
    res = await _translate_errors(
        svc.execute_pull(repo_path, remote=remote, branch=branch, strategy=strategy)
    )
    if res.pulled:
        return {"pulled": True, "stdout": res.stdout, "status": res.status}
    return {
        "pulled": False,
        "error": res.error,
        "conflict_or_dirty_state": res.conflict_or_dirty_state,
        "recovery": res.recovery,
    }


@mcp.tool()
async def git_stage_and_commit(
    repo_path: str,
    paths: list[str],
    message: str,
    dry_run: bool = True,
    confirm: bool = False,
) -> dict:
    """Stage only explicitly named paths and commit. Preview by default; requires dry_run=false and confirm=true."""
    svc = get_container().git_service
    if dry_run or not confirm:
        preview = await _translate_errors(
            svc.preview_stage_and_commit(repo_path, paths=paths, message=message)
        )
        return {
            "dry_run": True,
            "paths": preview.paths,
            "tracked_diff": preview.tracked_diff,
            "untracked_paths": preview.untracked_paths,
            "message": preview.message,
            "warning": preview.warning,
        }
    res = await _translate_errors(
        svc.execute_stage_and_commit(repo_path, paths=paths, message=message)
    )
    return {
        "committed": res.committed,
        "commit_sha": res.commit_sha,
        "branch": res.branch,
        "summary": res.summary,
    }


@mcp.tool()
async def git_push(
    repo_path: str,
    remote: str = "origin",
    branch: Optional[str] = None,
    allow_main_push: bool = False,
    dry_run: bool = True,
    confirm: bool = False,
) -> dict:
    """Push without force. main/master requires allow_main_push=true; all pushes require confirm=true."""
    svc = get_container().git_service
    if dry_run or not confirm:
        preview = await _translate_errors(
            svc.preview_push(
                repo_path, remote=remote, branch=branch, allow_main_push=allow_main_push
            )
        )
        return {
            "dry_run": True,
            "remote": preview.remote,
            "branch": preview.branch,
            "branch_protection": preview.branch_protection,
            "dry_run_output": preview.dry_run_output,
            "warning": preview.warning,
        }
    res = await _translate_errors(
        svc.execute_push(
            repo_path, remote=remote, branch=branch, allow_main_push=allow_main_push
        )
    )
    return {
        "pushed": res.pushed,
        "remote": res.remote,
        "branch": res.branch,
        "commit_sha": res.commit_sha,
        "stdout": res.stdout,
        "stderr": res.stderr,
        "branch_protection": res.branch_protection,
    }


@mcp.tool()
async def render_ui_screenshot(
    url: str,
    output_path: str = "screenshots/preview.png",
    viewport: str = "desktop",
    color_scheme: str = "dark",
    full_page: bool = True,
    selector: Optional[str] = None,
    wait_until: str = "networkidle",
    settle_ms: int = 500,
) -> dict:
    """Render a local/deployed URL using Playwright and return screenshot path plus base64 PNG."""
    res = await _translate_errors(
        get_container().screenshot_service.capture(
            url=url,
            output_path=output_path,
            viewport=viewport,
            color_scheme=color_scheme,
            full_page=full_page,
            selector=selector,
            wait_until=wait_until,
            settle_ms=settle_ms,
            enforce_containment=False,
        )
    )
    return {
        "screenshot_path": res.screenshot_path,
        "mime_type": res.mime_type,
        "base64_png": res.base64_png,
        "url": res.url,
        "viewport": res.viewport,
        "color_scheme": res.color_scheme,
        "http_status": res.http_status,
    }


@mcp.tool()
async def github_create_repository(
    name: str,
    description: str = "",
    private: bool = True,
    auto_init: bool = False,
    dry_run: bool = True,
    confirm: bool = False,
) -> dict:
    """Preview or create a GitHub repository. Writes require dry_run=false and confirm=true."""
    svc = get_container().github_service
    preview = svc.preview_create_repo(
        name=name, description=description, private=private, auto_init=auto_init
    )
    if dry_run or not confirm:
        return preview.model_dump(exclude={"preview_token", "expires_at"})
    res = await _translate_errors(
        svc.execute_create_repo(
            name=preview.name,
            description=preview.description,
            private=preview.private,
            auto_init=preview.auto_init,
        )
    )
    return res.model_dump(exclude={"audit_id"})


@mcp.tool()
async def github_update_repository_metadata(
    repository: str,
    description: Optional[str] = None,
    topics: Optional[list[str]] = None,
    dry_run: bool = True,
    confirm: bool = False,
) -> dict:
    """Preview or update repository description/topics. Writes require dry_run=false and confirm=true."""
    svc = get_container().github_service
    preview = await _translate_errors(
        svc.preview_update_repo_meta(repository, description=description, topics=topics)
    )
    if dry_run or not confirm:
        return preview.model_dump(exclude={"preview_token", "expires_at"})
    res = await _translate_errors(
        svc.execute_update_repo_meta(
            preview.repository, description=preview.new_description, topics=preview.new_topics
        )
    )
    return res.model_dump(exclude={"audit_id"})


@mcp.tool()
async def github_write_repository_file(
    repository: str,
    path: str,
    new_content: str,
    message: str = "Update file",
    branch: Optional[str] = None,
    dry_run: bool = True,
    confirm: bool = False,
) -> dict:
    """Preview or commit any file path to a GitHub repository. Writes require dry_run=false and confirm=true."""
    svc = get_container().github_service
    preview = await _translate_errors(
        svc.preview_repo_file_write(repository, path, new_content, message=message, branch=branch)
    )
    if dry_run or not confirm:
        return preview.model_dump(exclude={"preview_token", "expires_at"})
    res = await _translate_errors(
        svc.execute_repo_file_write(
            preview.repository,
            preview.path,
            new_content,
            preview.message,
            branch=preview.branch,
            expected_sha=preview.base_sha,
        )
    )
    return res.model_dump(exclude={"audit_id"})


def main() -> None:
    mcp.run()
