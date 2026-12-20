from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse

from github_bridge.core.container import BridgeContainer
from github_bridge.core.errors import NotFoundError, PathContainmentError
from github_bridge.core.models import ScreenshotRecord, ScreenshotResult
from github_bridge.web.deps import get_container, get_request_id
from github_bridge.web.schemas import CaptureMatrixRequest, CaptureScreenshotRequest

router = APIRouter(prefix="/screenshots", tags=["screenshots"])


@router.post("/capture", response_model=ScreenshotResult)
async def capture_screenshot(
    body: CaptureScreenshotRequest,
    container: BridgeContainer = Depends(get_container),
    request_id: str = Depends(get_request_id),
) -> ScreenshotResult:
    res = await container.screenshot_service.capture(
        url=body.url,
        output_path=None,
        viewport=body.viewport,
        color_scheme=body.color_scheme,
        full_page=body.full_page,
        selector=body.selector,
        wait_until=body.wait_until,
        settle_ms=body.settle_ms,
        enforce_containment=True,
    )
    rec = await container.store.add_screenshot(
        url=res.url,
        viewport=res.viewport_name,
        color_scheme=res.color_scheme,
        full_page=res.full_page,
        selector=res.selector,
        file_path=res.screenshot_path,
        http_status=res.http_status,
    )
    await container.store.log_audit(
        category="screenshot",
        action="screenshot.capture",
        phase="execute",
        status="success",
        target=res.url,
        summary=f"Captured {res.viewport_name}/{res.color_scheme} screenshot ({res.http_status})",
        details={"screenshot_id": rec.id, "selector": res.selector},
        request_id=request_id,
    )
    res.id = rec.id
    res.image_url = rec.image_url
    res.created_at = rec.created_at
    return res


@router.post("/matrix", response_model=list[ScreenshotResult])
async def capture_screenshot_matrix(
    body: CaptureMatrixRequest,
    container: BridgeContainer = Depends(get_container),
    request_id: str = Depends(get_request_id),
) -> list[ScreenshotResult]:
    results = await container.screenshot_service.capture_matrix(
        url=body.url,
        viewports=list(body.viewports),
        color_schemes=list(body.color_schemes),
        full_page=body.full_page,
        selector=body.selector,
        wait_until=body.wait_until,
        settle_ms=body.settle_ms,
    )
    for res in results:
        rec = await container.store.add_screenshot(
            url=res.url,
            viewport=res.viewport_name,
            color_scheme=res.color_scheme,
            full_page=res.full_page,
            selector=res.selector,
            file_path=res.screenshot_path,
            http_status=res.http_status,
        )
        res.id = rec.id
        res.image_url = rec.image_url
        res.created_at = rec.created_at
    await container.store.log_audit(
        category="screenshot",
        action="screenshot.capture_matrix",
        phase="execute",
        status="success",
        target=body.url,
        summary=f"Captured {len(results)}-shot matrix ({','.join(body.viewports)} x {','.join(body.color_schemes)})",
        request_id=request_id,
    )
    return results


@router.get("", response_model=list[ScreenshotRecord])
async def list_screenshots(
    limit: int = Query(default=50, ge=1, le=200),
    container: BridgeContainer = Depends(get_container),
) -> list[ScreenshotRecord]:
    return await container.store.list_screenshots(limit=limit)


@router.get("/{screenshot_id}/image")
async def get_screenshot_image(
    screenshot_id: int,
    container: BridgeContainer = Depends(get_container),
) -> FileResponse:
    rec = await container.store.get_screenshot(screenshot_id)
    if rec is None:
        raise NotFoundError(f"Screenshot {screenshot_id} not found.")
    path = Path(rec.file_path).resolve()
    root = container.config.screenshot_dir.resolve()
    if path != root and root not in path.parents:
        raise PathContainmentError("Screenshot path is outside configured SCREENSHOT_DIR.")
    if not path.is_file():
        raise NotFoundError("Screenshot image file no longer exists on disk.")
    return FileResponse(path=str(path), media_type="image/png", filename=path.name)


@router.delete("/{screenshot_id}")
async def delete_screenshot(
    screenshot_id: int,
    container: BridgeContainer = Depends(get_container),
) -> dict[str, bool]:
    file_path = await container.store.delete_screenshot(screenshot_id)
    if file_path is None:
        raise NotFoundError(f"Screenshot {screenshot_id} not found.")
    path = Path(file_path).resolve()
    root = container.config.screenshot_dir.resolve()
    if (path == root or root in path.parents) and path.is_file():
        path.unlink(missing_ok=True)
    return {"deleted": True}
