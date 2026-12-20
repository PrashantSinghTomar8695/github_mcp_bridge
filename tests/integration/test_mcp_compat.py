from __future__ import annotations

import base64
import inspect
import subprocess
from pathlib import Path
from unittest.mock import AsyncMock

import httpx
import pytest
import respx

from github_bridge import server
from github_bridge.core.config import BridgeSettings, RuntimeConfigState
from github_bridge.core.container import build_container
from github_bridge.infra.playwright_runner import PlaywrightRenderer


def _unwrap_tool(tool_obj):
    return getattr(tool_obj, "fn", tool_obj)


@respx.mock
async def test_mcp_all_13_tools_backward_compatible(tmp_path: Path) -> None:
    repo = tmp_path / "mcp-repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-b", "feature/mcp"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "MCP"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "mcp@example.com"], cwd=repo, check=True, capture_output=True)
    (repo / "README.md").write_text("# MCP\n", encoding="utf-8")
    subprocess.run(["git", "add", "README.md"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True)
    (repo / "README.md").write_text("# MCP v2\n", encoding="utf-8")

    fake_renderer = AsyncMock(spec=PlaywrightRenderer)

    async def _fake_shot(*, url, output_path: Path, **kwargs):
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(b"\x89PNG\r\n\x1a\nmcp")
        return base64.b64encode(b"\x89PNG\r\n\x1a\nmcp").decode("ascii"), 200, {"width": 1440, "height": 900}

    fake_renderer.capture.side_effect = _fake_shot

    cfg = RuntimeConfigState(
        BridgeSettings(
            GITHUB_TOKEN="github_pat_mcp_compat",
            GITHUB_DEFAULT_REPO="octo/repo",
            ALLOWED_REPO_ROOTS=str(tmp_path),
            DATA_DIR=str(tmp_path / "data"),
            SCREENSHOT_DIR=str(tmp_path / "shots"),
        )
    )
    container = build_container(config=cfg, playwright_renderer=fake_renderer)
    await container.startup()
    server.set_container(container)

    try:
        respx.get("https://api.github.com/user").mock(
            return_value=httpx.Response(200, json={"login": "octo", "name": "Octo", "bio": "Old", "html_url": "https://github.com/octo"})
        )
        respx.get("https://api.github.com/rate_limit").mock(
            return_value=httpx.Response(200, json={"rate": {"limit": 5000, "remaining": 4990}})
        )
        respx.get("https://api.github.com/repos/octo/repo").mock(
            return_value=httpx.Response(
                200,
                json={"full_name": "octo/repo", "html_url": "https://github.com/octo/repo", "private": False, "default_branch": "main", "permissions": {}, "archived": False},
            )
        )
        respx.get("https://api.github.com/repos/octo/octo/contents/README.md").mock(
            return_value=httpx.Response(404, json={"message": "Not Found"})
        )

        # Verify all 13 MCP tool functions exist and return expected shapes
        fn_auth = _unwrap_tool(server.github_auth_status)
        fn_val = _unwrap_tool(server.github_validate_repository)
        fn_upd = _unwrap_tool(server.github_update_profile)
        fn_rprev = _unwrap_tool(server.github_profile_readme_preview)
        fn_rwrite = _unwrap_tool(server.github_profile_readme_write)
        fn_synth = _unwrap_tool(server.profile_context_synthesis)
        fn_gen = _unwrap_tool(server.generate_futuristic_profile)
        fn_gstat = _unwrap_tool(server.git_status)
        fn_gauth = _unwrap_tool(server.git_auth_status)
        fn_gpull = _unwrap_tool(server.git_pull)
        fn_gcom = _unwrap_tool(server.git_stage_and_commit)
        fn_gpush = _unwrap_tool(server.git_push)
        fn_shot = _unwrap_tool(server.render_ui_screenshot)

        # Check safe defaults
        for mut_fn in (fn_upd, fn_rwrite, fn_gpull, fn_gcom, fn_gpush):
            sig = inspect.signature(mut_fn)
            assert sig.parameters["dry_run"].default is True
            assert sig.parameters["confirm"].default is False

        assert (await fn_auth())["authenticated"] is True
        assert (await fn_val("octo/repo"))["repository"] == "octo/repo"
        assert (await fn_upd(bio="New"))["dry_run"] is True
        assert (await fn_rprev("octo", "# Hi"))["repository"] == "octo/octo"
        assert (await fn_rwrite("octo", "# Hi"))["dry_run"] is True
        assert (await fn_synth(str(repo), "octo"))["files_considered"] >= 1
        assert fn_gen("octo")["github_markdown_safe"] is True
        assert (await fn_gstat(str(repo)))["branch"] == "feature/mcp"
        assert "remotes" in (await fn_gauth(str(repo)))
        assert (await fn_gpull(str(repo)))["dry_run"] is True
        assert (await fn_gcom(str(repo), ["README.md"], "msg"))["dry_run"] is True

        # Push to main blocked as ValueError (original MCP error contract)
        with pytest.raises(ValueError, match="main/master blocked"):
            await fn_gpush(str(repo), branch="main")

        shot_out = await fn_shot("http://127.0.0.1:5173", output_path=str(tmp_path / "out.png"))
        assert shot_out["mime_type"] == "image/png"
        assert shot_out["http_status"] == 200
    finally:
        server.set_container(None)
        await container.shutdown()
