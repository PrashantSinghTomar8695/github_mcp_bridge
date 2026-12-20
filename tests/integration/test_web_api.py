from __future__ import annotations

import base64
import subprocess
from pathlib import Path
from unittest.mock import AsyncMock

import httpx
import respx

from github_bridge.core.config import BridgeSettings, RuntimeConfigState
from github_bridge.core.container import build_container
from github_bridge.infra.playwright_runner import PlaywrightRenderer
from github_bridge.web.app import create_app


def _make_git_repo(repo: Path) -> None:
    repo.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-b", "feature/web"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Web Tester"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "web@example.com"], cwd=repo, check=True, capture_output=True)
    (repo / "README.md").write_text("# Demo\n", encoding="utf-8")
    subprocess.run(["git", "add", "README.md"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True)


async def test_localhost_security_guards(tmp_path: Path) -> None:
    cfg = RuntimeConfigState(
        BridgeSettings(DATA_DIR=str(tmp_path / "data"), SCREENSHOT_DIR=str(tmp_path / "shots"))
    )
    container = build_container(config=cfg)
    await container.startup()
    app = create_app(container, csrf_token="test-csrf-secret", allow_test_hosts=True)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:8765") as client:
        # Bad Host rejected (DNS rebinding guard)
        r_host = await client.get("/api/v1/health", headers={"Host": "evil.attacker.com"})
        assert r_host.status_code == 403
        assert r_host.json()["error"]["code"] == "HOST_NOT_ALLOWED"

        # Missing CSRF rejected on mutating request
        r_no_csrf = await client.patch("/api/v1/settings", json={"context_max_files": 40})
        assert r_no_csrf.status_code == 403
        assert r_no_csrf.json()["error"]["code"] == "CSRF_TOKEN_INVALID"

        # Cross-origin rejected even with CSRF
        r_origin = await client.patch(
            "/api/v1/settings",
            json={"context_max_files": 40},
            headers={"X-Bridge-CSRF": "test-csrf-secret", "Origin": "https://evil.example"},
        )
        assert r_origin.status_code == 403
        assert r_origin.json()["error"]["code"] == "ORIGIN_NOT_ALLOWED"

        # Valid bootstrap + settings update (never leaks raw token!)
        boot = await client.get("/api/v1/session/bootstrap")
        assert boot.status_code == 200
        csrf = boot.json()["csrf_token"]
        assert csrf == "test-csrf-secret"

        upd = await client.patch(
            "/api/v1/settings",
            json={
                "session_github_token": "github_pat_super_secret_value_123",
                "github_default_repo": "octo/repo",
            },
            headers={"X-Bridge-CSRF": csrf},
        )
        assert upd.status_code == 200
        body = upd.json()
        assert body["token_status"]["configured"] is True
        assert body["token_status"]["source"] == "session_override"
        assert "super_secret_value" not in upd.text

    await container.shutdown()


@respx.mock
async def test_github_profile_and_readme_two_phase_flows(tmp_path: Path) -> None:
    cfg = RuntimeConfigState(
        BridgeSettings(
            GITHUB_TOKEN="github_pat_test_123",
            GITHUB_DEFAULT_REPO="octo/demo",
            DATA_DIR=str(tmp_path / "data"),
            SCREENSHOT_DIR=str(tmp_path / "shots"),
        )
    )
    container = build_container(config=cfg)
    await container.startup()
    app = create_app(container, csrf_token="csrf-123", allow_test_hosts=True)

    respx.get("https://api.github.com/user").mock(
        return_value=httpx.Response(
            200,
            json={
                "login": "octo",
                "name": "Octo Dev",
                "bio": "Old bio",
                "html_url": "https://github.com/octo",
            },
        )
    )
    respx.get("https://api.github.com/rate_limit").mock(
        return_value=httpx.Response(200, json={"rate": {"limit": 5000, "remaining": 4999, "used": 1}})
    )
    respx.patch("https://api.github.com/user").mock(
        return_value=httpx.Response(
            200,
            json={"bio": "New bio", "html_url": "https://github.com/octo"},
        )
    )
    respx.get("https://api.github.com/repos/octo/demo").mock(
        return_value=httpx.Response(
            200,
            json={
                "full_name": "octo/demo",
                "html_url": "https://github.com/octo/demo",
                "private": False,
                "default_branch": "main",
                "permissions": {"push": True, "pull": True},
                "archived": False,
            },
        )
    )
    old_readme_b64 = base64.b64encode(b"# Old\n").decode("ascii")
    get_readme_route = respx.get("https://api.github.com/repos/octo/octo/contents/README.md").mock(
        return_value=httpx.Response(200, json={"type": "file", "content": old_readme_b64, "sha": "sha111"})
    )
    respx.get("https://api.github.com/repos/octo/octo").mock(
        return_value=httpx.Response(200, json={"default_branch": "main"})
    )
    put_readme_route = respx.put("https://api.github.com/repos/octo/octo/contents/README.md").mock(
        return_value=httpx.Response(
            200,
            json={"commit": {"sha": "abc999def", "html_url": "https://github.com/octo/octo/commit/abc999def"}},
        )
    )

    headers = {"X-Bridge-CSRF": "csrf-123"}
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:8765") as client:
        auth = await client.get("/api/v1/github/auth")
        assert auth.status_code == 200
        assert auth.json()["login"] == "octo"

        val = await client.post("/api/v1/github/repositories/validate", json={}, headers=headers)
        assert val.status_code == 200
        assert val.json()["repository"] == "octo/demo"

        # Profile two-phase flow
        prev = await client.post("/api/v1/github/profile/preview", json={"bio": "New bio"}, headers=headers)
        assert prev.status_code == 200
        token = prev.json()["preview_token"]

        # confirm=false blocked
        blocked = await client.post(
            "/api/v1/github/profile/execute",
            json={"preview_token": token, "confirm": False},
            headers=headers,
        )
        assert blocked.status_code == 409

        # confirm=true succeeds
        done = await client.post(
            "/api/v1/github/profile/execute",
            json={"preview_token": token, "confirm": True},
            headers=headers,
        )
        assert done.status_code == 200
        assert done.json()["updated"]["bio"] == "New bio"

        # Replay of token rejected
        replay = await client.post(
            "/api/v1/github/profile/execute",
            json={"preview_token": token, "confirm": True},
            headers=headers,
        )
        assert replay.status_code == 409
        assert replay.json()["error"]["code"] == "INVALID_PREVIEW_TOKEN"

        # README generate -> preview -> execute
        gen = await client.post(
            "/api/v1/profile/readme/generate",
            json={"username": "octo", "style": "Cyber-Minimal"},
            headers=headers,
        )
        assert gen.status_code == 200
        md = gen.json()["content"]
        assert "SYSTEMS ONLINE" in md

        r_prev = await client.post(
            "/api/v1/profile/readme/preview",
            json={"username": "octo", "new_content": md, "message": "Update README"},
            headers=headers,
        )
        assert r_prev.status_code == 200
        r_tok = r_prev.json()["preview_token"]
        assert "--- a/README.md" in r_prev.json()["diff"]

        r_exec = await client.post(
            "/api/v1/profile/readme/execute",
            json={"preview_token": r_tok, "confirm": True},
            headers=headers,
        )
        assert r_exec.status_code == 200
        assert r_exec.json()["commit_sha"] == "abc999def"
        # Execute must use the previewed base_sha without re-fetching latest remote sha (TOCTOU guard)
        assert get_readme_route.call_count == 1
        assert '"sha":"sha111"' in put_readme_route.calls[0].request.content.decode("utf-8").replace(" ", "")

        # Audit log captured events
        audit = await client.get("/api/v1/audit")
        assert audit.status_code == 200
        assert audit.json()["total"] >= 4

    await container.shutdown()


async def test_git_and_screenshot_web_api(tmp_path: Path) -> None:
    roots = tmp_path / "projects"
    repo = roots / "app-one"
    _make_git_repo(repo)
    (repo / "README.md").write_text("# Demo Updated\n", encoding="utf-8")

    # Mock PlaywrightRenderer to write a tiny valid PNG header
    fake_renderer = AsyncMock(spec=PlaywrightRenderer)

    async def _fake_capture(*, url, output_path: Path, viewport, color_scheme, full_page, selector, wait_until, settle_ms):
        png_bytes = b"\x89PNG\r\n\x1a\nfake-png-content"
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(png_bytes)
        return base64.b64encode(png_bytes).decode("ascii"), 200, {"width": 1440, "height": 900}

    fake_renderer.capture.side_effect = _fake_capture

    cfg = RuntimeConfigState(
        BridgeSettings(
            ALLOWED_REPO_ROOTS=str(roots),
            DATA_DIR=str(tmp_path / "data"),
            SCREENSHOT_DIR=str(tmp_path / "shots"),
        )
    )
    container = build_container(config=cfg, playwright_renderer=fake_renderer)
    await container.startup()
    app = create_app(container, csrf_token="csrf-git", allow_test_hosts=True)
    headers = {"X-Bridge-CSRF": "csrf-git"}

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:8765") as client:
        # Discovery + favorites
        disc = await client.get("/api/v1/git/repos/discover")
        assert disc.status_code == 200
        assert len(disc.json()) == 1

        fav = await client.post(
            "/api/v1/git/repos/favorites", json={"path": str(repo), "label": "App One"}, headers=headers
        )
        assert fav.status_code == 200
        fav_id = fav.json()["id"]

        # Status + commit two-phase
        st = await client.post("/api/v1/git/status", json={"repo_path": str(repo)}, headers=headers)
        assert st.status_code == 200
        assert st.json()["clean"] is False

        c_prev = await client.post(
            "/api/v1/git/commit/preview",
            json={"repo_path": str(repo), "paths": ["README.md"], "message": "docs: update"},
            headers=headers,
        )
        assert c_prev.status_code == 200
        c_tok = c_prev.json()["preview_token"]

        c_exec = await client.post(
            "/api/v1/git/commit/execute",
            json={"preview_token": c_tok, "confirm": True},
            headers=headers,
        )
        assert c_exec.status_code == 200
        assert c_exec.json()["committed"] is True

        # Screenshot capture -> fetch image -> delete
        shot = await client.post(
            "/api/v1/screenshots/capture",
            json={"url": "http://127.0.0.1:5173", "viewport": "desktop", "color_scheme": "dark"},
            headers=headers,
        )
        assert shot.status_code == 200
        shot_id = shot.json()["id"]
        img = await client.get(f"/api/v1/screenshots/{shot_id}/image")
        assert img.status_code == 200
        assert img.headers["content-type"] == "image/png"

        deleted = await client.delete(f"/api/v1/screenshots/{shot_id}", headers=headers)
        assert deleted.status_code == 200
        assert deleted.json()["deleted"] is True

        del_fav = await client.delete(f"/api/v1/git/repos/favorites/{fav_id}", headers=headers)
        assert del_fav.status_code == 200

    await container.shutdown()
