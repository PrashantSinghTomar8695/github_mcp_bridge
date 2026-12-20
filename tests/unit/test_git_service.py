from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from github_bridge.core.config import BridgeSettings, RuntimeConfigState
from github_bridge.core.errors import SafetyViolationError, ValidationError
from github_bridge.core.models import FavoriteRepo
from github_bridge.core.services.git_service import GitService
from github_bridge.infra.git_runner import GitRunner


def _init_temp_repo(path: Path, branch: str = "main") -> None:
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-b", branch], cwd=path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Test Bot"], cwd=path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "bot@example.com"], cwd=path, check=True, capture_output=True)
    (path / "README.md").write_text("# Hello\n", encoding="utf-8")
    subprocess.run(["git", "add", "README.md"], cwd=path, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "initial commit"], cwd=path, check=True, capture_output=True)


async def test_git_status_auth_stage_commit_and_discovery(tmp_path: Path) -> None:
    repo = tmp_path / "sample-repo"
    _init_temp_repo(repo, branch="feature/demo")
    subprocess.run(
        ["git", "remote", "add", "origin", "https://user:supersecret@github.com/octo/sample.git"],
        cwd=repo,
        check=True,
        capture_output=True,
    )

    cfg = RuntimeConfigState(BridgeSettings(ALLOWED_REPO_ROOTS=str(tmp_path)))
    svc = GitService(cfg, GitRunner())

    # Clean status
    st = await svc.status(str(repo))
    assert st.branch == "feature/demo"
    assert st.clean is True
    assert st.files == []

    # Auth status redacts embedded credentials
    auth = await svc.auth_status(str(repo))
    assert len(auth.remotes) == 1
    assert "[REDACTED]" in auth.remotes[0].url
    assert "supersecret" not in auth.remotes[0].url
    assert auth.remotes[0].transport == "https"

    # Modify tracked + create untracked file
    (repo / "README.md").write_text("# Hello World\n", encoding="utf-8")
    (repo / "notes.txt").write_text("draft\n", encoding="utf-8")

    st_dirty = await svc.status(str(repo))
    assert st_dirty.clean is False
    paths = {f.path for f in st_dirty.files}
    assert {"README.md", "notes.txt"} <= paths

    # Implicit '.' must fail
    with pytest.raises(SafetyViolationError):
        await svc.preview_stage_and_commit(str(repo), ["."], "bad commit")

    # Explicit path preview & commit leaves notes.txt untouched
    preview = await svc.preview_stage_and_commit(str(repo), ["README.md"], "Update readme")
    assert "+# Hello World" in preview.tracked_diff
    commit_res = await svc.execute_stage_and_commit(str(repo), ["README.md"], "Update readme")
    assert commit_res.committed is True
    assert len(commit_res.commit_sha) >= 7

    st_after = await svc.status(str(repo))
    assert [f.path for f in st_after.files] == ["notes.txt"]

    # Discovery finds repo and marks favorite
    favs = [FavoriteRepo(id=1, path=str(repo), label="Sample", created_at="2026-01-01T00:00:00Z")]
    discovered = await svc.discover_repositories(favs)
    assert len(discovered) == 1
    assert discovered[0].name == "sample-repo"
    assert discovered[0].is_favorite is True
    assert discovered[0].branch == "feature/demo"


async def test_git_push_blocks_main_and_pull_validates_strategy(tmp_path: Path) -> None:
    repo = tmp_path / "main-repo"
    _init_temp_repo(repo, branch="main")
    cfg = RuntimeConfigState(BridgeSettings(ALLOWED_REPO_ROOTS=str(tmp_path)))
    svc = GitService(cfg, GitRunner())

    with pytest.raises(SafetyViolationError, match="main/master blocked"):
        await svc.preview_push(str(repo), allow_main_push=False)

    with pytest.raises(ValidationError, match="ff-only or rebase"):
        await svc.preview_pull(str(repo), strategy="merge")

    pull_prev = await svc.preview_pull(str(repo), strategy="rebase")
    assert pull_prev.command == "git pull --rebase origin main"


async def test_git_commit_isolates_selected_paths_and_parses_unicode(tmp_path: Path) -> None:
    repo = tmp_path / "iso-repo"
    _init_temp_repo(repo, branch="feature/iso")
    cfg = RuntimeConfigState(BridgeSettings(ALLOWED_REPO_ROOTS=str(tmp_path)))
    svc = GitService(cfg, GitRunner())

    # Pre-stage an unrelated file that the user did NOT select
    (repo / "unrelated.txt").write_text("staged earlier\n", encoding="utf-8")
    subprocess.run(["git", "add", "unrelated.txt"], cwd=repo, check=True, capture_output=True)

    # Create a non-ASCII filename with a space
    unicode_name = "café notes.txt"
    (repo / unicode_name).write_text("hello\n", encoding="utf-8")
    (repo / "README.md").write_text("# Updated\n", encoding="utf-8")

    st = await svc.status(str(repo))
    found_paths = {f.path for f in st.files}
    assert unicode_name in found_paths
    assert "unrelated.txt" in found_paths

    # Commit ONLY README.md and café notes.txt; unrelated.txt must stay staged and uncommitted
    res = await svc.execute_stage_and_commit(str(repo), ["README.md", unicode_name], "Scoped commit")
    assert res.committed is True

    committed_files = subprocess.run(
        ["git", "show", "--name-only", "--pretty=format:", "HEAD"],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    ).stdout
    assert "unrelated.txt" not in committed_files
    assert "README.md" in committed_files

    st_after = await svc.status(str(repo))
    assert [f.path for f in st_after.files] == ["unrelated.txt"]


async def test_branch_protection_parses_dotted_repo_names(tmp_path: Path) -> None:
    repo = tmp_path / "dotted-repo"
    _init_temp_repo(repo, branch="feature/dots")
    subprocess.run(
        ["git", "remote", "add", "origin", "https://github.com/octo/resume.shop_v3.0.0.git"],
        cwd=repo,
        check=True,
        capture_output=True,
    )
    cfg = RuntimeConfigState(
        BridgeSettings(GITHUB_TOKEN="github_pat_test", ALLOWED_REPO_ROOTS=str(tmp_path))
    )
    mock_gh = AsyncMock()
    mock_gh.check_branch_protection.return_value = {"checked": True, "protected": False}
    svc = GitService(cfg, GitRunner(), mock_gh)

    res = await svc._branch_protection(repo, "origin", "feature/dots")
    assert res["checked"] is True
    mock_gh.check_branch_protection.assert_awaited_once_with("octo/resume.shop_v3.0.0", "feature/dots")
