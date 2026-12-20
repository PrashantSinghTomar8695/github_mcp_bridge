from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, Query

from github_bridge.core.container import BridgeContainer
from github_bridge.core.errors import NotFoundError, SafetyViolationError
from github_bridge.core.models import (
    DiscoveredRepo,
    FavoriteRepo,
    GitAuthStatusResult,
    GitCommitPreview,
    GitCommitResult,
    GitPullPreview,
    GitPullResult,
    GitPushPreview,
    GitPushResult,
    GitStatusResult,
)
from github_bridge.core.safety import PathGuard
from github_bridge.web.deps import get_container, get_request_id
from github_bridge.web.schemas import (
    ConfirmExecuteRequest,
    FavoriteRepoRequest,
    GitCommitPreviewRequest,
    GitPullPreviewRequest,
    GitPushPreviewRequest,
    GitRepoPathRequest,
)

router = APIRouter(prefix="/git", tags=["git"])


@router.get("/repos/discover", response_model=list[DiscoveredRepo])
async def discover_repos(
    max_depth: int = Query(default=3, ge=1, le=5),
    container: BridgeContainer = Depends(get_container),
) -> list[DiscoveredRepo]:
    favorites = await container.store.list_favorites()
    return await container.git_service.discover_repositories(favorites, max_depth=max_depth)


@router.get("/repos/favorites", response_model=list[FavoriteRepo])
async def list_favorites(
    container: BridgeContainer = Depends(get_container),
) -> list[FavoriteRepo]:
    return await container.store.list_favorites()


@router.post("/repos/favorites", response_model=FavoriteRepo)
async def add_favorite(
    body: FavoriteRepoRequest,
    container: BridgeContainer = Depends(get_container),
) -> FavoriteRepo:
    resolved = PathGuard.resolve_git_repo(body.path, container.config.allowed_repo_roots)
    label = (body.label or resolved.name).strip() or resolved.name
    return await container.store.upsert_favorite(str(resolved), label)


@router.delete("/repos/favorites/{fav_id}")
async def remove_favorite(
    fav_id: int,
    container: BridgeContainer = Depends(get_container),
) -> dict[str, bool]:
    deleted = await container.store.delete_favorite(fav_id)
    if not deleted:
        raise NotFoundError(f"Favorite repository {fav_id} not found.")
    return {"deleted": True}


@router.post("/status", response_model=GitStatusResult)
async def git_status(
    body: GitRepoPathRequest,
    container: BridgeContainer = Depends(get_container),
) -> GitStatusResult:
    return await container.git_service.status(body.repo_path)


@router.post("/auth-status", response_model=GitAuthStatusResult)
async def git_auth_status(
    body: GitRepoPathRequest,
    container: BridgeContainer = Depends(get_container),
) -> GitAuthStatusResult:
    return await container.git_service.auth_status(body.repo_path)


@router.post("/pull/preview", response_model=GitPullPreview)
async def preview_git_pull(
    body: GitPullPreviewRequest,
    container: BridgeContainer = Depends(get_container),
    request_id: str = Depends(get_request_id),
) -> GitPullPreview:
    preview = await container.git_service.preview_pull(
        body.repo_path, remote=body.remote, branch=body.branch, strategy=body.strategy
    )
    receipt = container.preview_tokens.issue(
        "git.pull",
        {
            "repo_path": preview.path,
            "remote": preview.remote,
            "branch": preview.branch,
            "strategy": preview.strategy,
        },
    )
    preview.preview_token = receipt.preview_token
    preview.expires_at = receipt.expires_at
    await container.store.log_audit(
        category="git",
        action="git.pull",
        phase="preview",
        status="success",
        target=preview.path,
        summary=f"Previewed {preview.command}",
        request_id=request_id,
    )
    return preview


@router.post("/pull/execute", response_model=GitPullResult)
async def execute_git_pull(
    body: ConfirmExecuteRequest,
    container: BridgeContainer = Depends(get_container),
    request_id: str = Depends(get_request_id),
) -> GitPullResult:
    if not body.confirm:
        raise SafetyViolationError("Explicit confirm=true is required to execute git pull.")
    params = container.preview_tokens.consume(body.preview_token, "git.pull")
    res = await container.git_service.execute_pull(
        params["repo_path"],
        remote=params["remote"],
        branch=params["branch"],
        strategy=params["strategy"],
    )
    audit_id = await container.store.log_audit(
        category="git",
        action="git.pull",
        phase="execute",
        status="success" if res.pulled else "error",
        target=params["repo_path"],
        summary=f"git pull ({params['strategy']}) {params['remote']}/{params['branch']}",
        details={"pulled": res.pulled, "error": res.error},
        error_code=None if res.pulled else "GIT_CONFLICT",
        request_id=request_id,
    )
    res.audit_id = audit_id
    return res


@router.post("/commit/preview", response_model=GitCommitPreview)
async def preview_git_commit(
    body: GitCommitPreviewRequest,
    container: BridgeContainer = Depends(get_container),
    request_id: str = Depends(get_request_id),
) -> GitCommitPreview:
    preview = await container.git_service.preview_stage_and_commit(
        body.repo_path, paths=body.paths, message=body.message
    )
    resolved = str(Path(body.repo_path).expanduser().resolve())
    receipt = container.preview_tokens.issue(
        "git.commit",
        {"repo_path": resolved, "paths": preview.paths, "message": preview.message},
    )
    preview.preview_token = receipt.preview_token
    preview.expires_at = receipt.expires_at
    await container.store.log_audit(
        category="git",
        action="git.stage_and_commit",
        phase="preview",
        status="success",
        target=resolved,
        summary=f"Previewed commit of {len(preview.paths)} file(s): {preview.message[:80]}",
        details={"paths": preview.paths},
        request_id=request_id,
    )
    return preview


@router.post("/commit/execute", response_model=GitCommitResult)
async def execute_git_commit(
    body: ConfirmExecuteRequest,
    container: BridgeContainer = Depends(get_container),
    request_id: str = Depends(get_request_id),
) -> GitCommitResult:
    if not body.confirm:
        raise SafetyViolationError("Explicit confirm=true is required to stage and commit files.")
    params = container.preview_tokens.consume(body.preview_token, "git.commit")
    res = await container.git_service.execute_stage_and_commit(
        params["repo_path"], paths=params["paths"], message=params["message"]
    )
    audit_id = await container.store.log_audit(
        category="git",
        action="git.stage_and_commit",
        phase="execute",
        status="success",
        target=params["repo_path"],
        summary=f"Committed {len(params['paths'])} file(s) on {res.branch}",
        details={"paths": params["paths"], "message": params["message"]},
        commit_sha=res.commit_sha,
        request_id=request_id,
    )
    res.audit_id = audit_id
    return res


@router.post("/push/preview", response_model=GitPushPreview)
async def preview_git_push(
    body: GitPushPreviewRequest,
    container: BridgeContainer = Depends(get_container),
    request_id: str = Depends(get_request_id),
) -> GitPushPreview:
    preview = await container.git_service.preview_push(
        body.repo_path,
        remote=body.remote,
        branch=body.branch,
        allow_main_push=body.allow_main_push,
    )
    resolved = str(Path(body.repo_path).expanduser().resolve())
    receipt = container.preview_tokens.issue(
        "git.push",
        {
            "repo_path": resolved,
            "remote": preview.remote,
            "branch": preview.branch,
            "allow_main_push": body.allow_main_push,
        },
    )
    preview.preview_token = receipt.preview_token
    preview.expires_at = receipt.expires_at
    await container.store.log_audit(
        category="git",
        action="git.push",
        phase="preview",
        status="success",
        target=f"{resolved} ({preview.remote}/{preview.branch})",
        summary=f"Previewed non-force push to {preview.remote}/{preview.branch}",
        details={"branch_protection": preview.branch_protection},
        request_id=request_id,
    )
    return preview


@router.post("/push/execute", response_model=GitPushResult)
async def execute_git_push(
    body: ConfirmExecuteRequest,
    container: BridgeContainer = Depends(get_container),
    request_id: str = Depends(get_request_id),
) -> GitPushResult:
    if not body.confirm:
        raise SafetyViolationError("Explicit confirm=true is required to execute git push.")
    params = container.preview_tokens.consume(body.preview_token, "git.push")
    res = await container.git_service.execute_push(
        params["repo_path"],
        remote=params["remote"],
        branch=params["branch"],
        allow_main_push=params["allow_main_push"],
    )
    audit_id = await container.store.log_audit(
        category="git",
        action="git.push",
        phase="execute",
        status="success",
        target=f"{params['repo_path']} ({res.remote}/{res.branch})",
        summary=f"Pushed {res.commit_sha[:8]} to {res.remote}/{res.branch}",
        details={"branch_protection": res.branch_protection},
        commit_sha=res.commit_sha,
        request_id=request_id,
    )
    res.audit_id = audit_id
    return res
