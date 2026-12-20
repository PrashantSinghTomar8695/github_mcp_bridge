from __future__ import annotations

import os
from pathlib import Path

from fastapi import APIRouter, Depends

from github_bridge.core.container import BridgeContainer
from github_bridge.core.config import PublicConfigSnapshot
from github_bridge.web.deps import get_container, get_csrf_token, get_request_id
from github_bridge.web.schemas import (
    HealthResponse,
    SessionBootstrapResponse,
    SettingsUpdateRequest,
)

APP_VERSION = "0.2.0"

router = APIRouter(tags=["session"])


def _check_playwright_installed() -> bool:
    try:
        from playwright.sync_api import sync_playwright

        # Fast check via Playwright browser cache directory without spawning driver when possible
        ms_pw = Path(os.getenv("PLAYWRIGHT_BROWSERS_PATH", "")) if os.getenv("PLAYWRIGHT_BROWSERS_PATH") else None
        if ms_pw and ms_pw.exists():
            return any(ms_pw.glob("chromium*"))
        local_app = os.getenv("LOCALAPPDATA")
        if local_app:
            candidate = Path(local_app) / "ms-playwright"
            if candidate.exists() and any(candidate.glob("chromium*")):
                return True
        home_cache = Path.home() / ".cache" / "ms-playwright"
        if home_cache.exists() and any(home_cache.glob("chromium*")):
            return True
        _ = sync_playwright
        return False
    except Exception:
        return False


@router.get("/health", response_model=HealthResponse)
async def health(container: BridgeContainer = Depends(get_container)) -> HealthResponse:
    sqlite_ready = container.store.db_path.exists()
    return HealthResponse(
        status="ok",
        version=APP_VERSION,
        sqlite_ready=sqlite_ready,
        playwright_chromium_installed=_check_playwright_installed(),
    )


@router.get("/session/bootstrap", response_model=SessionBootstrapResponse)
async def session_bootstrap(
    container: BridgeContainer = Depends(get_container),
    csrf_token: str = Depends(get_csrf_token),
) -> SessionBootstrapResponse:
    return SessionBootstrapResponse(
        csrf_token=csrf_token,
        version=APP_VERSION,
        config=container.config.snapshot(),
    )


@router.patch("/settings", response_model=PublicConfigSnapshot)
async def update_settings(
    body: SettingsUpdateRequest,
    container: BridgeContainer = Depends(get_container),
    request_id: str = Depends(get_request_id),
) -> PublicConfigSnapshot:
    snapshot = container.config.update(
        github_default_repo=body.github_default_repo,
        allowed_repo_roots=body.allowed_repo_roots,
        context_max_files=body.context_max_files,
        session_github_token=body.session_github_token,
        clear_session_token=body.clear_session_token,
    )
    changed_keys = [
        key
        for key, val in {
            "github_default_repo": body.github_default_repo is not None,
            "allowed_repo_roots": body.allowed_repo_roots is not None,
            "context_max_files": body.context_max_files is not None,
            "session_github_token": bool(body.session_github_token),
            "clear_session_token": body.clear_session_token,
        }.items()
        if val
    ]
    await container.store.log_audit(
        category="settings",
        action="settings.update",
        phase="execute",
        status="success",
        target="runtime-config",
        summary=f"Updated runtime settings: {', '.join(changed_keys) or 'none'}",
        details={"changed_keys": changed_keys, "token_source": snapshot.token_status.source},
        request_id=request_id,
    )
    return snapshot
