from __future__ import annotations

from fastapi import APIRouter, Depends

from github_bridge.core.container import BridgeContainer
from github_bridge.core.errors import SafetyViolationError
from github_bridge.core.models import (
    AuthStatusResult,
    CurrentProfileFields,
    ProfileUpdatePreview,
    ProfileUpdateResult,
    RepoValidationResult,
)
from github_bridge.web.deps import get_container, get_request_id
from github_bridge.web.schemas import (
    ConfirmExecuteRequest,
    ProfileUpdatePreviewRequest,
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
    if not body.confirm:
        raise SafetyViolationError(
            "Explicit confirm=true is required to update your public GitHub profile.",
            recovery="Check the confirmation box in the modal after reviewing the diff.",
        )
    params = container.preview_tokens.consume(body.preview_token, "github.profile.update")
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
