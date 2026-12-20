from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from github_bridge.core.config import BridgeSettings, RuntimeConfigState
from github_bridge.core.safety import PreviewTokenStore
from github_bridge.core.services.git_service import GitService
from github_bridge.core.services.github_service import GitHubService
from github_bridge.core.services.profile_service import ProfileSynthesisService
from github_bridge.core.services.screenshot_service import ScreenshotService
from github_bridge.infra.git_runner import GitRunner
from github_bridge.infra.github_client import GitHubClient
from github_bridge.infra.playwright_runner import PlaywrightRenderer
from github_bridge.infra.sqlite_store import SQLiteStore


@dataclass
class BridgeContainer:
    """Dependency injection container shared by MCP and FastAPI adapters."""

    config: RuntimeConfigState
    github_client: GitHubClient
    git_runner: GitRunner
    playwright_renderer: PlaywrightRenderer
    store: SQLiteStore
    preview_tokens: PreviewTokenStore
    github_service: GitHubService
    profile_service: ProfileSynthesisService
    git_service: GitService
    screenshot_service: ScreenshotService

    async def startup(self) -> None:
        await self.github_client.startup()
        await self.store.initialize()

    async def shutdown(self) -> None:
        await self.github_client.shutdown()


def build_container(
    *,
    settings: Optional[BridgeSettings] = None,
    config: Optional[RuntimeConfigState] = None,
    github_client: Optional[GitHubClient] = None,
    git_runner: Optional[GitRunner] = None,
    playwright_renderer: Optional[PlaywrightRenderer] = None,
    store: Optional[SQLiteStore] = None,
    preview_tokens: Optional[PreviewTokenStore] = None,
) -> BridgeContainer:
    cfg = config or RuntimeConfigState(settings or BridgeSettings())
    gh_client = github_client or GitHubClient(cfg)
    runner = git_runner or GitRunner()
    renderer = playwright_renderer or PlaywrightRenderer()
    db_store = store or SQLiteStore(cfg.data_dir / "state.db")
    tokens = preview_tokens or PreviewTokenStore()

    gh_service = GitHubService(cfg, gh_client)
    prof_service = ProfileSynthesisService(cfg, gh_service)
    g_service = GitService(cfg, runner, gh_service)
    shot_service = ScreenshotService(cfg, renderer)

    return BridgeContainer(
        config=cfg,
        github_client=gh_client,
        git_runner=runner,
        playwright_renderer=renderer,
        store=db_store,
        preview_tokens=tokens,
        github_service=gh_service,
        profile_service=prof_service,
        git_service=g_service,
        screenshot_service=shot_service,
    )
