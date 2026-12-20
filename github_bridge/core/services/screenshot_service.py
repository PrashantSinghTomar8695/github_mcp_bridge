from __future__ import annotations

import asyncio
from typing import Optional

from github_bridge.core.config import RuntimeConfigState
from github_bridge.core.errors import ValidationError
from github_bridge.core.models import ScreenshotResult
from github_bridge.core.safety import PathGuard
from github_bridge.infra.playwright_runner import VIEWPORT_DIMENSIONS, PlaywrightRenderer

ALLOWED_COLOR_SCHEMES = {"dark", "light", "no-preference"}
ALLOWED_WAIT_UNTIL = {"load", "domcontentloaded", "networkidle"}


class ScreenshotService:
    """Captures UI screenshots via Playwright with URL validation and path containment."""

    def __init__(self, config: RuntimeConfigState, renderer: PlaywrightRenderer) -> None:
        self._config = config
        self._renderer = renderer

    async def capture(
        self,
        *,
        url: str,
        output_path: Optional[str] = None,
        viewport: str = "desktop",
        color_scheme: str = "dark",
        full_page: bool = True,
        selector: Optional[str] = None,
        wait_until: str = "networkidle",
        settle_ms: int = 500,
        enforce_containment: bool = True,
    ) -> ScreenshotResult:
        if viewport not in VIEWPORT_DIMENSIONS:
            raise ValidationError("viewport must be desktop, tablet, or mobile.")
        if color_scheme not in ALLOWED_COLOR_SCHEMES:
            raise ValidationError("color_scheme must be dark, light, or no-preference.")
        if wait_until not in ALLOWED_WAIT_UNTIL:
            raise ValidationError("wait_until must be load, domcontentloaded, or networkidle.")

        safe_url = PathGuard.validate_screenshot_url(url)
        resolved_out = PathGuard.resolve_screenshot_output(
            output_path,
            self._config.screenshot_dir,
            enforce_containment=enforce_containment,
        )

        payload, http_status, dims = await self._renderer.capture(
            url=safe_url,
            output_path=resolved_out,
            viewport=viewport,  # type: ignore[arg-type]
            color_scheme=color_scheme,  # type: ignore[arg-type]
            full_page=full_page,
            selector=selector,
            wait_until=wait_until,  # type: ignore[arg-type]
            settle_ms=settle_ms,
        )
        return ScreenshotResult(
            screenshot_path=str(resolved_out),
            mime_type="image/png",
            base64_png=payload,
            url=safe_url,
            viewport=dims,
            viewport_name=viewport,  # type: ignore[arg-type]
            color_scheme=color_scheme,  # type: ignore[arg-type]
            full_page=full_page,
            selector=selector,
            http_status=http_status,
        )

    async def capture_matrix(
        self,
        *,
        url: str,
        viewports: list[str],
        color_schemes: list[str],
        full_page: bool = True,
        selector: Optional[str] = None,
        wait_until: str = "networkidle",
        settle_ms: int = 500,
    ) -> list[ScreenshotResult]:
        if not viewports or not color_schemes:
            raise ValidationError("Select at least one viewport and one color scheme.")
        combos = [(vp, cs) for vp in viewports for cs in color_schemes][:6]
        tasks = [
            self.capture(
                url=url,
                viewport=vp,
                color_scheme=cs,
                full_page=full_page,
                selector=selector,
                wait_until=wait_until,
                settle_ms=settle_ms,
                enforce_containment=True,
            )
            for vp, cs in combos
        ]
        return list(await asyncio.gather(*tasks))
