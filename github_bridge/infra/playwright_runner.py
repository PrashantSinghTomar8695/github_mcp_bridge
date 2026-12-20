from __future__ import annotations

import asyncio
import base64
from pathlib import Path
from typing import Optional

from playwright.async_api import async_playwright

from github_bridge.core.errors import ExternalServiceError
from github_bridge.core.models import ColorSchemeName, ViewportName, WaitUntilName

VIEWPORT_DIMENSIONS: dict[ViewportName, dict[str, int]] = {
    "desktop": {"width": 1440, "height": 900},
    "tablet": {"width": 820, "height": 1180},
    "mobile": {"width": 390, "height": 844},
}


class PlaywrightRenderer:
    """Headless Chromium screenshot renderer with concurrency bounding."""

    def __init__(self, max_concurrency: int = 2) -> None:
        self._semaphore = asyncio.Semaphore(max_concurrency)

    async def capture(
        self,
        *,
        url: str,
        output_path: Path,
        viewport: ViewportName = "desktop",
        color_scheme: ColorSchemeName = "dark",
        full_page: bool = True,
        selector: Optional[str] = None,
        wait_until: WaitUntilName = "networkidle",
        settle_ms: int = 500,
    ) -> tuple[str, Optional[int], dict[str, int]]:
        dims = VIEWPORT_DIMENSIONS[viewport]
        output_path.parent.mkdir(parents=True, exist_ok=True)
        async with self._semaphore:
            try:
                async with async_playwright() as pw:
                    browser = await pw.chromium.launch(headless=True)
                    page = await browser.new_page(
                        viewport=dims,
                        color_scheme=color_scheme,
                        device_scale_factor=1,
                    )
                    try:
                        response = await page.goto(url, wait_until=wait_until, timeout=60000)
                        await page.add_style_tag(
                            content=(
                                "*,*::before,*::after{"
                                "animation-duration:0s!important;"
                                "transition-duration:0s!important;"
                                "caret-color:transparent!important}"
                            )
                        )
                        await page.wait_for_timeout(max(0, min(settle_ms, 10000)))
                        if selector:
                            element = page.locator(selector).first
                            await element.wait_for(state="visible", timeout=15000)
                            await element.screenshot(path=str(output_path), animations="disabled")
                        else:
                            await page.screenshot(
                                path=str(output_path),
                                full_page=full_page,
                                animations="disabled",
                            )
                        payload = base64.b64encode(output_path.read_bytes()).decode("ascii")
                        http_status = response.status if response else None
                        return payload, http_status, dims
                    finally:
                        await browser.close()
            except Exception as exc:
                msg = str(exc)
                recovery = None
                if "Executable doesn't exist" in msg or "playwright install" in msg.lower():
                    recovery = "Run 'python -m playwright install chromium' to install the Chromium browser."
                raise ExternalServiceError(
                    f"Playwright screenshot failed: {msg}",
                    recovery=recovery,
                ) from exc
