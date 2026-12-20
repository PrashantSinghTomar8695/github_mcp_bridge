from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from fastapi import APIRouter, Depends

from github_bridge.core.container import BridgeContainer
from github_bridge.core.config import PublicConfigSnapshot
from github_bridge.web.deps import get_container, get_csrf_token, get_request_id
from github_bridge.web.schemas import (
    HealthResponse,
    McpConfigSnippetResponse,
    SessionBootstrapResponse,
    SettingsUpdateRequest,
)

APP_VERSION = "0.2.0"

router = APIRouter(tags=["session"])


def _check_playwright_installed() -> bool:
    candidates: list[Path] = []
    if env_path := os.getenv("PLAYWRIGHT_BROWSERS_PATH"):
        candidates.append(Path(env_path))
    if local_app := os.getenv("LOCALAPPDATA"):
        candidates.append(Path(local_app) / "ms-playwright")
    candidates.extend([
        Path.home() / ".cache" / "ms-playwright",
        Path.home() / "Library" / "Caches" / "ms-playwright",
    ])
    return any(c.exists() and any(c.glob("chromium*")) for c in candidates)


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
    persisted = False
    if body.persist_to_env:
        container.config.save_to_dotenv()
        persisted = True
    changed_keys = [
        key
        for key, val in {
            "github_default_repo": body.github_default_repo is not None,
            "allowed_repo_roots": body.allowed_repo_roots is not None,
            "context_max_files": body.context_max_files is not None,
            "session_github_token": bool(body.session_github_token),
            "clear_session_token": body.clear_session_token,
            "persist_to_env": persisted,
        }.items()
        if val
    ]
    await container.store.log_audit(
        category="settings",
        action="settings.update",
        phase="execute",
        status="success",
        target=".env" if persisted else "runtime-config",
        summary=f"Updated runtime settings: {', '.join(changed_keys) or 'none'}",
        details={"changed_keys": changed_keys, "token_source": snapshot.token_status.source},
        request_id=request_id,
    )
    return snapshot


@router.get("/session/mcp-config", response_model=McpConfigSnippetResponse)
async def get_mcp_config_snippet(
    container: BridgeContainer = Depends(get_container),
) -> McpConfigSnippetResponse:
    python_path = str(Path(sys.executable).resolve()).replace("\\", "/")
    cwd = str(Path.cwd().resolve()).replace("\\", "/")
    env_block: dict[str, str] = {
        "GITHUB_TOKEN": "${GITHUB_TOKEN}",
        "GITHUB_DEFAULT_REPO": container.config.github_default_repo or "owner/repository",
    }
    if container.config.allowed_repo_roots_raw:
        env_block["ALLOWED_REPO_ROOTS"] = ";".join(container.config.allowed_repo_roots_raw)
    payload = {
        "mcpServers": {
            "github-bridge": {
                "command": python_path,
                "args": ["-m", "github_bridge.server"],
                "env": env_block,
            }
        }
    }
    return McpConfigSnippetResponse(
        python_path=python_path,
        cwd=cwd,
        snippet_json=json.dumps(payload, indent=2),
    )
