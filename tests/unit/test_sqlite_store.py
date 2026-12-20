from __future__ import annotations

from pathlib import Path

from github_bridge.infra.sqlite_store import SQLiteStore


async def test_sqlite_store_audit_favorites_and_screenshots(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "state.db")
    await store.initialize()

    # Audit events redact secrets and support filters
    ev_id = await store.log_audit(
        category="git",
        action="git.stage_and_commit",
        phase="execute",
        status="success",
        target="C:/repo",
        summary="Committed with ghp_secretToken12345",
        details={"note": "https://user:pass@github.com/a/b.git"},
        commit_sha="deadbeef1234",
        request_id="req_1",
    )
    assert ev_id > 0

    events, total = await store.list_audit(category="git", search="deadbeef")
    assert total == 1
    assert "[REDACTED_TOKEN]" in events[0].summary
    assert "ghp_secret" not in events[0].summary
    assert "pass@" not in str(events[0].details)

    # Favorites CRUD
    fav = await store.upsert_favorite("C:/repo", "My Repo")
    assert fav.label == "My Repo"
    favs = await store.list_favorites()
    assert len(favs) == 1
    assert await store.delete_favorite(fav.id) is True
    assert await store.list_favorites() == []

    # Screenshots CRUD
    shot = await store.add_screenshot(
        url="http://127.0.0.1:8765",
        viewport="desktop",
        color_scheme="dark",
        full_page=True,
        selector=None,
        file_path=str(tmp_path / "shot.png"),
        http_status=200,
    )
    assert shot.image_url == f"/api/v1/screenshots/{shot.id}/image"
    fetched = await store.get_screenshot(shot.id)
    assert fetched is not None and fetched.url == "http://127.0.0.1:8765"
    assert len(await store.list_screenshots()) == 1
    deleted_path = await store.delete_screenshot(shot.id)
    assert deleted_path == str(tmp_path / "shot.png")
