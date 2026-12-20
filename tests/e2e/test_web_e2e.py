from __future__ import annotations

import re
import socket
import subprocess
import threading
import time
from pathlib import Path

import httpx
import pytest
import uvicorn
from playwright.async_api import async_playwright, expect

from github_bridge.core.config import BridgeSettings, RuntimeConfigState
from github_bridge.core.container import build_container
from github_bridge.web.app import DEFAULT_STATIC_DIR, create_app


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _init_e2e_repo(repo: Path) -> None:
    repo.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-b", "feature/e2e"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "E2E"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "e2e@example.com"], cwd=repo, check=True, capture_output=True)
    (repo / "README.md").write_text("# E2E Repo\n", encoding="utf-8")
    subprocess.run(["git", "add", "README.md"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "initial"], cwd=repo, check=True, capture_output=True)
    (repo / "README.md").write_text("# E2E Repo Modified\n", encoding="utf-8")


@pytest.mark.asyncio
async def test_live_web_console_e2e_smoke(tmp_path: Path) -> None:
    assert (DEFAULT_STATIC_DIR / "index.html").is_file(), "Run 'cd frontend && npm run build' before E2E tests."

    roots = tmp_path / "repos"
    repo = roots / "demo-e2e-repo"
    _init_e2e_repo(repo)

    cfg = RuntimeConfigState(
        BridgeSettings(
            GITHUB_TOKEN="",
            ALLOWED_REPO_ROOTS=str(roots),
            DATA_DIR=str(tmp_path / "data"),
            SCREENSHOT_DIR=str(tmp_path / "shots"),
        )
    )
    container = build_container(config=cfg)
    app = create_app(container)

    port = _find_free_port()
    base_url = f"http://127.0.0.1:{port}"
    uv_config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    uv_server = uvicorn.Server(uv_config)
    thread = threading.Thread(target=uv_server.run, daemon=True)
    thread.start()

    try:
        # Wait for health endpoint
        for _ in range(50):
            try:
                resp = httpx.get(f"{base_url}/api/v1/health", timeout=1.0)
                if resp.status_code == 200:
                    break
            except Exception:
                time.sleep(0.1)
        else:
            pytest.fail("Live uvicorn server did not become healthy in time.")

        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=True)
            page = await browser.new_page(viewport={"width": 1440, "height": 900})
            try:
                await page.goto(base_url, wait_until="networkidle")
                await page.get_by_text("System Overview & Repository Validator").wait_for(state="visible")

                # Verify repo discovery quick-switcher found demo-e2e-repo
                await page.get_by_text("demo-e2e-repo").wait_for(state="visible")
                await page.get_by_text("demo-e2e-repo").click()

                # Navigate to Safe Git Workbench and verify dirty file is shown
                await page.get_by_role("link", name="Safe Git Workbench").click()
                await page.get_by_text("feature/e2e").first.wait_for(state="visible")
                await page.get_by_text("README.md").first.wait_for(state="visible")

                # Navigate to Profile & README Studio and generate a preset
                await page.get_by_role("link", name="Profile & README").click()
                await page.get_by_placeholder("your-login").fill("octo-e2e")
                await page.get_by_role("button", name="Generate Preset Markdown").click()
                await expect(page.locator("textarea").first).to_have_value(
                    re.compile("OPERATOR PROFILE")
                )

                # Toggle light/dark theme
                assert "dark" in (await page.locator("html").get_attribute("class") or "")
                await page.get_by_role("button", name="Switch to light mode").click()
                assert "dark" not in (await page.locator("html").get_attribute("class") or "")

                # Open & close Settings Drawer
                await page.get_by_role("button", name="Settings").click()
                await page.get_by_text("Local Runtime Settings").wait_for(state="visible")
                await page.get_by_role("button", name="Close settings").click()

                # Navigate to Playwright Studio and capture a real screenshot of the live app!
                await page.get_by_role("link", name="Playwright Studio").click()
                await page.get_by_label("Target HTTP(S) URL").fill(base_url)
                await page.get_by_role("button", name="Capture Screenshot").click()
                await page.get_by_role("link", name="Download PNG").wait_for(state="visible", timeout=30000)

                # Navigate to Activity & Audit Log and confirm screenshot capture was logged
                await page.get_by_role("link", name="Activity & Audit").click()
                await page.get_by_text("screenshot.capture").wait_for(state="visible")
            finally:
                await browser.close()
    finally:
        uv_server.should_exit = True
        thread.join(timeout=5)
