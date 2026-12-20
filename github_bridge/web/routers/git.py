from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, Query

from github_bridge.core.container import BridgeContainer
from github_bridge.core.errors import NotFoundError
from github_bridge.core.models import (
    DiscoveredRepo,
    FavoriteRepo,
    GitAuthStatusResult,
    GitBranchListResult,
    GitBranchPreview,
    GitBranchResult,
    GitCommitPreview,
    GitCommitResult,
    GitLogEntry,
    GitPullPreview,
    GitPullResult,
    GitPushPreview,
    GitPushResult,
    GitRemotePreview,
    GitRemoteResult,
    GitStashPreview,
    GitStashResult,
    GitStatusResult,
)
from github_bridge.core.safety import PathGuard
from github_bridge.web.deps import consume_confirmed, get_container, get_request_id
from github_bridge.web.schemas import (
    ConfirmExecuteRequest,
    FavoriteRepoRequest,
    GitBranchPreviewRequest,
    GitCommitDiffRequest,
    GitCommitPreviewRequest,
    GitFileDiffRequest,
    GitPullPreviewRequest,
    GitPushPreviewRequest,
    GitRemotePreviewRequest,
    GitRepoPathRequest,
    GitStashPreviewRequest,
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
    params = consume_confirmed(
        container, body, "git.pull", "Explicit confirm=true is required to execute git pull."
    )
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
    params = consume_confirmed(
        container, body, "git.commit", "Explicit confirm=true is required to stage and commit files."
    )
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
    params = consume_confirmed(
        container, body, "git.push", "Explicit confirm=true is required to execute git push."
    )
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


# ---------- Branches, Remotes, Log, Diff & Stash (#4, #11) ----------


@router.post("/branches", response_model=GitBranchListResult)
async def list_branches(
    body: GitRepoPathRequest,
    container: BridgeContainer = Depends(get_container),
) -> GitBranchListResult:
    return await container.git_service.list_branches(body.repo_path)


@router.post("/branches/preview", response_model=GitBranchPreview)
async def preview_checkout_branch(
    body: GitBranchPreviewRequest,
    container: BridgeContainer = Depends(get_container),
) -> GitBranchPreview:
    preview = await container.git_service.preview_checkout_branch(
        body.repo_path, body.branch, create=body.create
    )
    receipt = container.preview_tokens.issue(
        "git.branch", {"repo_path": preview.path, "branch": preview.branch, "create": preview.create}
    )
    preview.preview_token = receipt.preview_token
    preview.expires_at = receipt.expires_at
    return preview


@router.post("/branches/execute", response_model=GitBranchResult)
async def execute_checkout_branch(
    body: ConfirmExecuteRequest,
    container: BridgeContainer = Depends(get_container),
    request_id: str = Depends(get_request_id),
) -> GitBranchResult:
    params = consume_confirmed(
        container, body, "git.branch", "Explicit confirm=true is required to switch or create a branch."
    )
    res = await container.git_service.execute_checkout_branch(
        params["repo_path"], params["branch"], create=params["create"]
    )
    res.audit_id = await container.store.log_audit(
        category="git",
        action="git.checkout_branch",
        phase="execute",
        status="success",
        target=params["repo_path"],
        summary=f"{'Created and switched' if res.created else 'Switched'} to branch {res.branch}",
        request_id=request_id,
    )
    return res


@router.post("/remotes/preview", response_model=GitRemotePreview)
async def preview_add_remote(
    body: GitRemotePreviewRequest,
    container: BridgeContainer = Depends(get_container),
) -> GitRemotePreview:
    preview = await container.git_service.preview_add_remote(body.repo_path, body.name, body.url)
    receipt = container.preview_tokens.issue(
        "git.remote", {"repo_path": preview.path, "name": preview.name, "url": preview.url}
    )
    preview.preview_token = receipt.preview_token
    preview.expires_at = receipt.expires_at
    return preview


@router.post("/remotes/execute", response_model=GitRemoteResult)
async def execute_add_remote(
    body: ConfirmExecuteRequest,
    container: BridgeContainer = Depends(get_container),
    request_id: str = Depends(get_request_id),
) -> GitRemoteResult:
    params = consume_confirmed(
        container, body, "git.remote", "Explicit confirm=true is required to configure a Git remote."
    )
    res = await container.git_service.execute_add_remote(
        params["repo_path"], params["name"], params["url"]
    )
    res.audit_id = await container.store.log_audit(
        category="git",
        action="git.remote_configure",
        phase="execute",
        status="success",
        target=params["repo_path"],
        summary=f"Configured remote {res.name} -> {res.url}",
        request_id=request_id,
    )
    return res


@router.post("/log", response_model=list[GitLogEntry])
async def git_recent_log(
    body: GitRepoPathRequest,
    limit: int = Query(default=15, ge=1, le=50),
    container: BridgeContainer = Depends(get_container),
) -> list[GitLogEntry]:
    return await container.git_service.recent_log(body.repo_path, limit=limit)


@router.post("/diff/file")
async def git_file_diff(
    body: GitFileDiffRequest,
    container: BridgeContainer = Depends(get_container),
) -> dict[str, str]:
    return {"path": body.path, "diff": await container.git_service.file_diff(body.repo_path, body.path)}


@router.post("/diff/commit")
async def git_commit_diff(
    body: GitCommitDiffRequest,
    container: BridgeContainer = Depends(get_container),
) -> dict[str, str]:
    return {"sha": body.sha, "diff": await container.git_service.commit_diff(body.repo_path, body.sha)}


@router.post("/stash/preview", response_model=GitStashPreview)
async def preview_git_stash(
    body: GitStashPreviewRequest,
    container: BridgeContainer = Depends(get_container),
) -> GitStashPreview:
    preview = await container.git_service.preview_stash(
        body.repo_path, body.action, message=body.message
    )
    receipt = container.preview_tokens.issue(
        "git.stash",
        {"repo_path": preview.path, "action": preview.action, "message": preview.message},
    )
    preview.preview_token = receipt.preview_token
    preview.expires_at = receipt.expires_at
    return preview


@router.post("/stash/execute", response_model=GitStashResult)
async def execute_git_stash(
    body: ConfirmExecuteRequest,
    container: BridgeContainer = Depends(get_container),
    request_id: str = Depends(get_request_id),
) -> GitStashResult:
    params = consume_confirmed(
        container, body, "git.stash", "Explicit confirm=true is required to run git stash."
    )
    res = await container.git_service.execute_stash(
        params["repo_path"], params["action"], message=params["message"]
    )
    res.audit_id = await container.store.log_audit(
        category="git",
        action=f"git.stash_{res.action}",
        phase="execute",
        status="success",
        target=params["repo_path"],
        summary=f"Executed git stash {res.action}",
        request_id=request_id,
    )
    return res
