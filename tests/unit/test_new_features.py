from __future__ import annotations

import base64
import subprocess
from pathlib import Path
from unittest.mock import AsyncMock

import httpx
import respx

from github_bridge.core.config import BridgeSettings, RuntimeConfigState
from github_bridge.core.container import build_container
from github_bridge.core.errors import SafetyViolationError
from github_bridge.core.safety import scan_commit_paths
from github_bridge.core.services.git_service import GitService
from github_bridge.core.services.profile_service import ProfileSynthesisService
from github_bridge.infra.git_runner import GitRunner
from github_bridge.infra.playwright_runner import PlaywrightRenderer
from github_bridge.web.app import create_app


def _init_repo(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-b", "main"], cwd=path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=path, check=True, capture_output=True)
    (path / "README.md").write_text("# Demo\n", encoding="utf-8")
    subprocess.run(["git", "add", "README.md"], cwd=path, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=path, check=True, capture_output=True)


def test_save_to_dotenv_and_secret_commit_scanner(tmp_path: Path) -> None:
    cfg = RuntimeConfigState(
        BridgeSettings(
            GITHUB_TOKEN="github_pat_unit_1234567890",
            GITHUB_DEFAULT_REPO="octo/demo",
            ALLOWED_REPO_ROOTS=str(tmp_path),
            CONTEXT_MAX_FILES=55,
        )
    )
    env_file = tmp_path / ".env"
    env_file.write_text("# keep comment\nOTHER_VAR=1\nGITHUB_DEFAULT_REPO=old/repo\n", encoding="utf-8")
    cfg.save_to_dotenv(env_file)
    saved = env_file.read_text(encoding="utf-8")
    assert "OTHER_VAR=1" in saved
    assert "GITHUB_DEFAULT_REPO=octo/demo" in saved
    assert "CONTEXT_MAX_FILES=55" in saved

    # Secret & .env & private key scanner (#7)
    (tmp_path / "leak.txt").write_text("key = ghp_1234567890abcdefghij\n", encoding="utf-8")
    (tmp_path / "id.pem").write_text("-----BEGIN RSA PRIVATE KEY-----\nabc\n", encoding="utf-8")
    warnings = scan_commit_paths(tmp_path, [".env", "leak.txt", "id.pem"])
    assert any("Sensitive env file" in w for w in warnings)
    assert any("GitHub token" in w for w in warnings)
    assert any("Private key" in w for w in warnings)


def test_svg_banner_builder_escapes_xml() -> None:
    svg = ProfileSynthesisService.render_banner_svg(
        username="octo",
        display_name="Alice <Admin> & Co",
        subtitle="Edge & Systems",
        pills=["Rust", "Python"],
        accent="#22D3EE",
        secondary="not-a-color",
        animated=True,
    )
    assert svg.startswith("<svg ")
    assert "ALICE &lt;ADMIN&gt; &amp; CO" in svg
    assert "<Admin>" not in svg
    assert "#6366F1" in svg  # fallback for invalid hex


async def test_git_branches_remotes_log_diff_and_stash(tmp_path: Path) -> None:
    repo = tmp_path / "wb"
    _init_repo(repo)
    cfg = RuntimeConfigState(BridgeSettings(ALLOWED_REPO_ROOTS=str(tmp_path)))
    svc = GitService(cfg, GitRunner())

    # Remote rejects embedded credentials
    try:
        await svc.preview_add_remote(str(repo), "origin", "https://user:secret@github.com/a/b.git")
        raise AssertionError("Expected SafetyViolationError")
    except SafetyViolationError:
        pass

    rem = await svc.execute_add_remote(str(repo), "origin", "https://github.com/octo/wb.git")
    assert rem.added is True

    # Create & switch branch on clean tree
    br = await svc.execute_checkout_branch(str(repo), "feat/new-ui", create=True)
    assert br.branch == "feat/new-ui" and br.created is True
    listed = await svc.list_branches(str(repo))
    assert listed.current == "feat/new-ui"
    assert {"main", "feat/new-ui"} <= set(listed.branches)

    # Modify file -> file_diff + stash push/pop + log
    (repo / "README.md").write_text("# Changed\n", encoding="utf-8")
    fdiff = await svc.file_diff(str(repo), "README.md")
    assert "+# Changed" in fdiff

    stashed = await svc.execute_stash(str(repo), "push", message="wip")
    assert stashed.ok is True
    assert (await svc.status(str(repo))).clean is True

    popped = await svc.execute_stash(str(repo), "pop")
    assert popped.ok is True
    assert (await svc.status(str(repo))).clean is False

    logs = await svc.recent_log(str(repo), limit=5)
    assert len(logs) == 1 and logs[0].subject == "init"
    cdiff = await svc.commit_diff(str(repo), logs[0].sha)
    assert "README.md" in cdiff


@respx.mock
async def test_new_web_api_endpoints_mcp_snippet_ops_and_matrix(tmp_path: Path) -> None:
    fake_renderer = AsyncMock(spec=PlaywrightRenderer)

    async def _fake_shot(*, url, output_path: Path, viewport, color_scheme, **kwargs):
        png = b"\x89PNG\r\n\x1a\nmatrix"
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(png)
        return base64.b64encode(png).decode("ascii"), 200, {"width": 1440, "height": 900}

    fake_renderer.capture.side_effect = _fake_shot

    cfg = RuntimeConfigState(
        BridgeSettings(
            GITHUB_TOKEN="github_pat_ops_1234567890",
            GITHUB_DEFAULT_REPO="octo/demo",
            DATA_DIR=str(tmp_path / "data"),
            SCREENSHOT_DIR=str(tmp_path / "shots"),
        )
    )
    container = build_container(config=cfg, playwright_renderer=fake_renderer)
    await container.startup()
    app = create_app(container, csrf_token="csrf-ops", allow_test_hosts=True)
    headers = {"X-Bridge-CSRF": "csrf-ops"}

    respx.post("https://api.github.com/user/repos").mock(
        return_value=httpx.Response(201, json={"full_name": "octo/new-repo", "html_url": "https://github.com/octo/new-repo", "private": False, "default_branch": "main"})
    )
    respx.get("https://api.github.com/repos/octo/demo").mock(
        return_value=httpx.Response(200, json={"full_name": "octo/demo", "default_branch": "main", "description": "Old", "topics": []})
    )
    respx.post("https://api.github.com/repos/octo/demo/pulls").mock(
        return_value=httpx.Response(201, json={"number": 7, "title": "Add features", "html_url": "https://github.com/octo/demo/pull/7"})
    )
    respx.get("https://api.github.com/repos/octo/demo/releases").mock(
        return_value=httpx.Response(200, json=[])
    )
    respx.get("https://api.github.com/repos/octo/demo/commits").mock(
        return_value=httpx.Response(200, json=[{"sha": "abcdef1234567", "commit": {"message": "feat: ship it"}}])
    )
    respx.post("https://api.github.com/repos/octo/demo/releases").mock(
        return_value=httpx.Response(201, json={"id": 99, "tag_name": "v0.3.0", "html_url": "https://github.com/octo/demo/releases/tag/v0.3.0"})
    )

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:8765") as client:
        # #12 mcp.json snippet never exposes real token
        mcp_cfg = await client.get("/api/v1/session/mcp-config")
        assert mcp_cfg.status_code == 200
        assert "${GITHUB_TOKEN}" in mcp_cfg.json()["snippet_json"]
        assert "github_pat_ops" not in mcp_cfg.text

        # #8 Banner SVG render
        b_res = await client.post(
            "/api/v1/profile/banner/render",
            json={"username": "octo", "display_name": "Octo Dev"},
            headers=headers,
        )
        assert b_res.status_code == 200
        assert "<svg " in b_res.json()["svg"]

        # #3 Create repo two-phase
        c_prev = await client.post(
            "/api/v1/github/repositories/create/preview",
            json={"name": "new-repo", "private": False},
            headers=headers,
        )
        assert c_prev.status_code == 200
        c_exec = await client.post(
            "/api/v1/github/repositories/create/execute",
            json={"preview_token": c_prev.json()["preview_token"], "confirm": True},
            headers=headers,
        )
        assert c_exec.status_code == 200
        assert c_exec.json()["repository"] == "octo/new-repo"

        # #10 Open PR two-phase
        pr_prev = await client.post(
            "/api/v1/github/pulls/preview",
            json={"title": "Add features", "head": "feat/all"},
            headers=headers,
        )
        assert pr_prev.status_code == 200
        pr_exec = await client.post(
            "/api/v1/github/pulls/execute",
            json={"preview_token": pr_prev.json()["preview_token"], "confirm": True},
            headers=headers,
        )
        assert pr_exec.status_code == 200
        assert pr_exec.json()["number"] == 7

        # #13 Draft notes + publish release two-phase
        notes = await client.get("/api/v1/github/releases/draft-notes")
        assert notes.status_code == 200
        assert "feat: ship it" in notes.json()["suggested_notes"]

        rel_prev = await client.post(
            "/api/v1/github/releases/preview",
            json={"tag_name": "v0.3.0", "body": notes.json()["suggested_notes"]},
            headers=headers,
        )
        rel_exec = await client.post(
            "/api/v1/github/releases/execute",
            json={"preview_token": rel_prev.json()["preview_token"], "confirm": True},
            headers=headers,
        )
        assert rel_exec.status_code == 200
        assert rel_exec.json()["tag_name"] == "v0.3.0"

        # #5 Screenshot matrix capture (2x2 = 4 shots)
        mat = await client.post(
            "/api/v1/screenshots/matrix",
            json={"url": "http://127.0.0.1:8765", "viewports": ["desktop", "mobile"], "color_schemes": ["dark", "light"]},
            headers=headers,
        )
        assert mat.status_code == 200
        assert len(mat.json()) == 4

    await container.shutdown()
