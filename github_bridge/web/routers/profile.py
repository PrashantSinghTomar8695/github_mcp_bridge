from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query

from github_bridge.core.container import BridgeContainer
from github_bridge.core.models import (
    ContextSynthesisResult,
    FuturisticProfileResult,
    ReadmeCurrentResult,
    ReadmePreviewResult,
    ReadmeWriteResult,
)
from github_bridge.web.deps import consume_confirmed, get_container, get_request_id
from github_bridge.web.schemas import (
    BannerSvgRequest,
    BannerSvgResponse,
    ConfirmExecuteRequest,
    ContextSynthesisRequest,
    GenerateProfileRequest,
    ReadmePreviewRequest,
)

router = APIRouter(prefix="/profile", tags=["profile"])


@router.get("/readme", response_model=ReadmeCurrentResult)
async def get_profile_readme(
    username: str = Query(..., min_length=1, max_length=39),
    branch: Optional[str] = Query(default=None),
    container: BridgeContainer = Depends(get_container),
) -> ReadmeCurrentResult:
    return await container.github_service.get_profile_readme(username=username, branch=branch)


@router.post("/readme/generate", response_model=FuturisticProfileResult)
async def generate_readme_preset(
    body: GenerateProfileRequest,
    container: BridgeContainer = Depends(get_container),
) -> FuturisticProfileResult:
    return container.profile_service.generate_futuristic_profile(
        username=body.username,
        style=body.style,
        headline=body.headline,
        projects=[p.model_dump() for p in body.projects],
        stack=body.stack,
    )


@router.post("/readme/synthesize", response_model=ContextSynthesisResult)
async def synthesize_workspace_context(
    body: ContextSynthesisRequest,
    container: BridgeContainer = Depends(get_container),
    request_id: str = Depends(get_request_id),
) -> ContextSynthesisResult:
    res = await container.profile_service.synthesize_workspace_context(
        workspace_path=body.workspace_path,
        username=body.username,
        preserve_marked_blocks=body.preserve_marked_blocks,
        enforce_allowed_roots=True,
    )
    await container.store.log_audit(
        category="profile",
        action="profile.context_synthesis",
        phase="read",
        status="success",
        target=res.workspace,
        summary=f"Scanned {res.files_considered} workspace signal files for {body.username}",
        details={"preserved_blocks": res.preserved_block_names},
        request_id=request_id,
    )
    return res


@router.post("/readme/preview", response_model=ReadmePreviewResult)
async def preview_profile_readme(
    body: ReadmePreviewRequest,
    container: BridgeContainer = Depends(get_container),
    request_id: str = Depends(get_request_id),
) -> ReadmePreviewResult:
    preview = await container.github_service.preview_profile_readme(
        username=body.username,
        new_content=body.new_content,
        branch=body.branch,
        for_write=True,
    )
    receipt = container.preview_tokens.issue(
        "profile.readme.write",
        {
            "username": body.username,
            "new_content": body.new_content,
            "message": body.message,
            "branch": body.branch,
            "base_sha": preview.base_sha,
        },
    )
    preview.preview_token = receipt.preview_token
    preview.expires_at = receipt.expires_at
    await container.store.log_audit(
        category="profile",
        action="profile.readme_write",
        phase="preview",
        status="success",
        target=preview.repository,
        summary=f"Previewed README diff for {preview.repository}",
        details={"branch": body.branch, "exists": preview.exists},
        request_id=request_id,
    )
    return preview


@router.post("/readme/execute", response_model=ReadmeWriteResult)
async def execute_profile_readme_write(
    body: ConfirmExecuteRequest,
    container: BridgeContainer = Depends(get_container),
    request_id: str = Depends(get_request_id),
) -> ReadmeWriteResult:
    params = consume_confirmed(
        container,
        body,
        "profile.readme.write",
        "Explicit confirm=true is required to commit README.md to GitHub.",
    )
    res = await container.github_service.execute_profile_readme_write(
        username=params["username"],
        new_content=params["new_content"],
        message=params["message"],
        branch=params["branch"],
        expected_sha=params["base_sha"],
        use_expected_sha=True,
    )
    audit_id = await container.store.log_audit(
        category="profile",
        action="profile.readme_write",
        phase="execute",
        status="success",
        target=res.repository,
        summary=f"Committed README.md to {res.repository}",
        details={"commit_url": res.commit_url, "message": params["message"]},
        commit_sha=res.commit_sha,
        request_id=request_id,
    )
    res.audit_id = audit_id
    return res


@router.post("/banner/render", response_model=BannerSvgResponse)
async def render_banner_svg(
    body: BannerSvgRequest,
    container: BridgeContainer = Depends(get_container),
) -> BannerSvgResponse:
    svg = container.profile_service.render_banner_svg(
        username=body.username,
        display_name=body.display_name,
        subtitle=body.subtitle,
        pills=body.pills,
        accent=body.accent,
        secondary=body.secondary,
        status_text=body.status_text,
        animated=body.animated,
    )
    return BannerSvgResponse(svg=svg)
