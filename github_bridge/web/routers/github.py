from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, Query

from github_bridge.core.container import BridgeContainer
from github_bridge.core.models import (
    AuthStatusResult,
    CurrentProfileFields,
    ProfileUpdatePreview,
    ProfileUpdateResult,
    PullRequestPreview,
    PullRequestResult,
    PullRequestSummary,
    ReleaseDraftNotes,
    ReleasePreview,
    ReleaseResult,
    ReleaseSummary,
    RepoCreatePreview,
    RepoCreateResult,
    RepoFilePreview,
    RepoFileWriteResult,
    RepoMetaPreview,
    RepoMetaResult,
    RepoValidationResult,
    WorkflowRunSummary,
)
from github_bridge.core.safety import validate_repo_name
from github_bridge.web.deps import consume_confirmed, get_container, get_request_id
from github_bridge.web.schemas import (
    ConfirmExecuteRequest,
    ProfileUpdatePreviewRequest,
    PullRequestPreviewRequest,
    ReleasePreviewRequest,
    RepoCreatePreviewRequest,
    RepoFilePreviewRequest,
    RepoMetaPreviewRequest,
    RerunWorkflowPreviewRequest,
    ValidateRepoRequest,
)

router = APIRouter(prefix="/github", tags=["github"])


@router.get("/auth", response_model=AuthStatusResult)
async def github_auth_status(
    container: BridgeContainer = Depends(get_container),
) -> AuthStatusResult:
    return await container.github_service.auth_status()


@router.post("/repositories/validate", response_model=RepoValidationResult)
async def validate_repository(
    body: ValidateRepoRequest,
    container: BridgeContainer = Depends(get_container),
    request_id: str = Depends(get_request_id),
) -> RepoValidationResult:
    res = await container.github_service.validate_repository(body.repository)
    await container.store.log_audit(
        category="github",
        action="github.validate_repository",
        phase="read",
        status="success",
        target=res.repository,
        summary=f"Validated repository {res.repository} (default: {res.default_branch})",
        details={"private": res.private, "archived": res.archived},
        request_id=request_id,
    )
    return res


@router.get("/profile", response_model=CurrentProfileFields)
async def get_profile(
    container: BridgeContainer = Depends(get_container),
) -> CurrentProfileFields:
    return await container.github_service.get_current_profile()


@router.post("/profile/preview", response_model=ProfileUpdatePreview)
async def preview_profile_update(
    body: ProfileUpdatePreviewRequest,
    container: BridgeContainer = Depends(get_container),
    request_id: str = Depends(get_request_id),
) -> ProfileUpdatePreview:
    preview = await container.github_service.preview_profile_update(
        bio=body.bio,
        name=body.name,
        location=body.location,
        blog=body.blog,
        company=body.company,
    )
    receipt = container.preview_tokens.issue(
        "github.profile.update", {"fields": preview.would_update}
    )
    preview.preview_token = receipt.preview_token
    preview.expires_at = receipt.expires_at
    await container.store.log_audit(
        category="github",
        action="github.update_profile",
        phase="preview",
        status="success",
        target="github:/user",
        summary=f"Previewed profile update ({', '.join(preview.would_update.keys())})",
        details={"fields": list(preview.would_update.keys())},
        request_id=request_id,
    )
    return preview


@router.post("/profile/execute", response_model=ProfileUpdateResult)
async def execute_profile_update(
    body: ConfirmExecuteRequest,
    container: BridgeContainer = Depends(get_container),
    request_id: str = Depends(get_request_id),
) -> ProfileUpdateResult:
    params = consume_confirmed(
        container,
        body,
        "github.profile.update",
        "Explicit confirm=true is required to update your public GitHub profile.",
    )
    fields = params["fields"]
    res = await container.github_service.execute_profile_update(fields)
    audit_id = await container.store.log_audit(
        category="github",
        action="github.update_profile",
        phase="execute",
        status="success",
        target=res.profile_url or "github:/user",
        summary=f"Updated GitHub profile fields: {', '.join(fields.keys())}",
        details={"updated": res.updated},
        request_id=request_id,
    )
    res.audit_id = audit_id
    return res


# ---------- Repository Create, Metadata & File Write (#3) ----------


@router.post("/repositories/create/preview", response_model=RepoCreatePreview)
async def preview_create_repo(
    body: RepoCreatePreviewRequest,
    container: BridgeContainer = Depends(get_container),
    request_id: str = Depends(get_request_id),
) -> RepoCreatePreview:
    preview = container.github_service.preview_create_repo(
        name=body.name, description=body.description, private=body.private, auto_init=body.auto_init
    )
    receipt = container.preview_tokens.issue(
        "github.repo.create",
        {
            "name": preview.name,
            "description": preview.description,
            "private": preview.private,
            "auto_init": preview.auto_init,
        },
    )
    preview.preview_token = receipt.preview_token
    preview.expires_at = receipt.expires_at
    await container.store.log_audit(
        category="github",
        action="github.create_repo",
        phase="preview",
        status="success",
        target=preview.name,
        summary=f"Previewed creating {'private' if preview.private else 'public'} repo '{preview.name}'",
        request_id=request_id,
    )
    return preview


@router.post("/repositories/create/execute", response_model=RepoCreateResult)
async def execute_create_repo(
    body: ConfirmExecuteRequest,
    container: BridgeContainer = Depends(get_container),
    request_id: str = Depends(get_request_id),
) -> RepoCreateResult:
    params = consume_confirmed(
        container, body, "github.repo.create", "Explicit confirm=true is required to create a repository."
    )
    res = await container.github_service.execute_create_repo(**params)
    res.audit_id = await container.store.log_audit(
        category="github",
        action="github.create_repo",
        phase="execute",
        status="success",
        target=res.repository,
        summary=f"Created {'private' if res.private else 'public'} repository {res.repository}",
        details={"url": res.url},
        request_id=request_id,
    )
    return res


@router.post("/repositories/meta/preview", response_model=RepoMetaPreview)
async def preview_update_repo_meta(
    body: RepoMetaPreviewRequest,
    container: BridgeContainer = Depends(get_container),
    request_id: str = Depends(get_request_id),
) -> RepoMetaPreview:
    preview = await container.github_service.preview_update_repo_meta(
        body.repository, description=body.description, topics=body.topics
    )
    receipt = container.preview_tokens.issue(
        "github.repo.meta",
        {
            "repository": preview.repository,
            "description": preview.new_description,
            "topics": preview.new_topics,
        },
    )
    preview.preview_token = receipt.preview_token
    preview.expires_at = receipt.expires_at
    await container.store.log_audit(
        category="github",
        action="github.update_repo_meta",
        phase="preview",
        status="success",
        target=preview.repository,
        summary=f"Previewed metadata/topics update on {preview.repository}",
        request_id=request_id,
    )
    return preview


@router.post("/repositories/meta/execute", response_model=RepoMetaResult)
async def execute_update_repo_meta(
    body: ConfirmExecuteRequest,
    container: BridgeContainer = Depends(get_container),
    request_id: str = Depends(get_request_id),
) -> RepoMetaResult:
    params = consume_confirmed(
        container, body, "github.repo.meta", "Explicit confirm=true is required to update repository metadata."
    )
    res = await container.github_service.execute_update_repo_meta(
        params["repository"], description=params["description"], topics=params["topics"]
    )
    res.audit_id = await container.store.log_audit(
        category="github",
        action="github.update_repo_meta",
        phase="execute",
        status="success",
        target=res.repository,
        summary=f"Updated metadata/topics on {res.repository}",
        details={"topics": res.topics},
        request_id=request_id,
    )
    return res


@router.post("/repositories/file/preview", response_model=RepoFilePreview)
async def preview_repo_file_write(
    body: RepoFilePreviewRequest,
    container: BridgeContainer = Depends(get_container),
    request_id: str = Depends(get_request_id),
) -> RepoFilePreview:
    preview = await container.github_service.preview_repo_file_write(
        body.repository, body.path, body.new_content, message=body.message, branch=body.branch
    )
    receipt = container.preview_tokens.issue(
        "github.repo.file",
        {
            "repository": preview.repository,
            "path": preview.path,
            "new_content": body.new_content,
            "message": preview.message,
            "branch": preview.branch,
            "expected_sha": preview.base_sha,
        },
    )
    preview.preview_token = receipt.preview_token
    preview.expires_at = receipt.expires_at
    await container.store.log_audit(
        category="github",
        action="github.repo_file_write",
        phase="preview",
        status="success",
        target=f"{preview.repository}/{preview.path}",
        summary=f"Previewed file write {preview.path} on {preview.repository}",
        request_id=request_id,
    )
    return preview


@router.post("/repositories/file/execute", response_model=RepoFileWriteResult)
async def execute_repo_file_write(
    body: ConfirmExecuteRequest,
    container: BridgeContainer = Depends(get_container),
    request_id: str = Depends(get_request_id),
) -> RepoFileWriteResult:
    params = consume_confirmed(
        container, body, "github.repo.file", "Explicit confirm=true is required to commit a repository file."
    )
    res = await container.github_service.execute_repo_file_write(**params)
    res.audit_id = await container.store.log_audit(
        category="github",
        action="github.repo_file_write",
        phase="execute",
        status="success",
        target=f"{res.repository}/{res.path}",
        summary=f"Committed {res.path} to {res.repository}",
        commit_sha=res.commit_sha,
        request_id=request_id,
    )
    return res


# ---------- Pull Requests & GitHub Actions (#10) ----------


@router.get("/pulls", response_model=list[PullRequestSummary])
async def list_pull_requests(
    repository: Optional[str] = Query(default=None),
    state: str = Query(default="open"),
    container: BridgeContainer = Depends(get_container),
) -> list[PullRequestSummary]:
    return await container.github_service.list_pull_requests(repository, state=state)


@router.post("/pulls/preview", response_model=PullRequestPreview)
async def preview_create_pr(
    body: PullRequestPreviewRequest,
    container: BridgeContainer = Depends(get_container),
    request_id: str = Depends(get_request_id),
) -> PullRequestPreview:
    preview = await container.github_service.preview_create_pr(
        body.repository,
        title=body.title,
        head=body.head,
        base=body.base,
        body=body.body,
        draft=body.draft,
    )
    receipt = container.preview_tokens.issue(
        "github.pr.create",
        {
            "repository": preview.repository,
            "title": preview.title,
            "head": preview.head,
            "base": preview.base,
            "body": preview.body,
            "draft": preview.draft,
        },
    )
    preview.preview_token = receipt.preview_token
    preview.expires_at = receipt.expires_at
    await container.store.log_audit(
        category="github",
        action="github.create_pr",
        phase="preview",
        status="success",
        target=preview.repository,
        summary=f"Previewed PR '{preview.title}' ({preview.head} -> {preview.base})",
        request_id=request_id,
    )
    return preview


@router.post("/pulls/execute", response_model=PullRequestResult)
async def execute_create_pr(
    body: ConfirmExecuteRequest,
    container: BridgeContainer = Depends(get_container),
    request_id: str = Depends(get_request_id),
) -> PullRequestResult:
    params = consume_confirmed(
        container, body, "github.pr.create", "Explicit confirm=true is required to open a pull request."
    )
    res = await container.github_service.execute_create_pr(**params)
    res.audit_id = await container.store.log_audit(
        category="github",
        action="github.create_pr",
        phase="execute",
        status="success",
        target=params["repository"],
        summary=f"Opened PR #{res.number}: {res.title}",
        details={"html_url": res.html_url},
        request_id=request_id,
    )
    return res


@router.get("/actions/runs", response_model=list[WorkflowRunSummary])
async def list_workflow_runs(
    repository: Optional[str] = Query(default=None),
    container: BridgeContainer = Depends(get_container),
) -> list[WorkflowRunSummary]:
    return await container.github_service.list_workflow_runs(repository)


@router.post("/actions/rerun/preview")
async def preview_rerun_workflow(
    body: RerunWorkflowPreviewRequest,
    container: BridgeContainer = Depends(get_container),
) -> dict[str, Any]:
    repo = validate_repo_name(body.repository, container.config.github_default_repo)
    receipt = container.preview_tokens.issue("github.actions.rerun", {"repository": repo, "run_id": body.run_id})
    return {
        "dry_run": True,
        "repository": repo,
        "run_id": body.run_id,
        "warning": f"Re-runs failed jobs for workflow run #{body.run_id} on {repo}.",
        "preview_token": receipt.preview_token,
        "expires_at": receipt.expires_at,
    }


@router.post("/actions/rerun/execute")
async def execute_rerun_workflow(
    body: ConfirmExecuteRequest,
    container: BridgeContainer = Depends(get_container),
    request_id: str = Depends(get_request_id),
) -> dict[str, Any]:
    params = consume_confirmed(
        container, body, "github.actions.rerun", "Explicit confirm=true is required to re-run failed jobs."
    )
    res = await container.github_service.rerun_failed_jobs(params["repository"], params["run_id"])
    await container.store.log_audit(
        category="github",
        action="github.actions_rerun",
        phase="execute",
        status="success",
        target=params["repository"],
        summary=f"Requested rerun of failed jobs for run #{params['run_id']}",
        request_id=request_id,
    )
    return res


# ---------- Releases & Tags (#13) ----------


@router.get("/releases", response_model=list[ReleaseSummary])
async def list_releases(
    repository: Optional[str] = Query(default=None),
    container: BridgeContainer = Depends(get_container),
) -> list[ReleaseSummary]:
    return await container.github_service.list_releases(repository)


@router.get("/releases/draft-notes", response_model=ReleaseDraftNotes)
async def draft_release_notes(
    repository: Optional[str] = Query(default=None),
    container: BridgeContainer = Depends(get_container),
) -> ReleaseDraftNotes:
    return await container.github_service.draft_release_notes(repository)


@router.post("/releases/preview", response_model=ReleasePreview)
async def preview_create_release(
    body: ReleasePreviewRequest,
    container: BridgeContainer = Depends(get_container),
    request_id: str = Depends(get_request_id),
) -> ReleasePreview:
    preview = container.github_service.preview_create_release(
        body.repository,
        tag_name=body.tag_name,
        name=body.name,
        body=body.body,
        target_commitish=body.target_commitish,
        draft=body.draft,
        prerelease=body.prerelease,
    )
    receipt = container.preview_tokens.issue(
        "github.release.create",
        {
            "repository": preview.repository,
            "tag_name": preview.tag_name,
            "name": preview.name,
            "body": preview.body,
            "target_commitish": preview.target_commitish,
            "draft": preview.draft,
            "prerelease": preview.prerelease,
        },
    )
    preview.preview_token = receipt.preview_token
    preview.expires_at = receipt.expires_at
    await container.store.log_audit(
        category="github",
        action="github.create_release",
        phase="preview",
        status="success",
        target=preview.repository,
        summary=f"Previewed release {preview.tag_name} on {preview.repository}",
        request_id=request_id,
    )
    return preview


@router.post("/releases/execute", response_model=ReleaseResult)
async def execute_create_release(
    body: ConfirmExecuteRequest,
    container: BridgeContainer = Depends(get_container),
    request_id: str = Depends(get_request_id),
) -> ReleaseResult:
    params = consume_confirmed(
        container, body, "github.release.create", "Explicit confirm=true is required to publish a GitHub Release."
    )
    res = await container.github_service.execute_create_release(**params)
    res.audit_id = await container.store.log_audit(
        category="github",
        action="github.create_release",
        phase="execute",
        status="success",
        target=params["repository"],
        summary=f"Published release {res.tag_name} on {params['repository']}",
        details={"html_url": res.html_url},
        request_id=request_id,
    )
    return res
