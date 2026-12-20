from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from github_bridge.core.config import BridgeSettings, RuntimeConfigState
from github_bridge.core.errors import PathContainmentError, ValidationError
from github_bridge.core.services.profile_service import ProfileSynthesisService


@pytest.mark.parametrize("style", ["Telemetry HUD", "Cyber-Minimal", "Monochrome Glass"])
def test_generate_futuristic_profile_presets(style: str) -> None:
    res = ProfileSynthesisService.generate_futuristic_profile(
        username="dev-ops",
        style=style,
        headline="Cloud • Automation",
        projects=[{"name": "Bridge", "url": "https://github.com/dev-ops/bridge", "description": "Safe automation"}],
        stack=["Python", "TypeScript"],
    )
    assert res.style == style
    assert res.github_markdown_safe is True
    assert "<!-- BEGIN:ABOUT -->" in res.content
    assert "<!-- END:ABOUT -->" in res.content
    assert "`Python` · `TypeScript`" in res.content
    assert "[Bridge](https://github.com/dev-ops/bridge)" in res.content


def test_generate_futuristic_profile_validation() -> None:
    with pytest.raises(ValidationError):
        ProfileSynthesisService.generate_futuristic_profile(username="alice", style="InvalidStyle")
    with pytest.raises(ValidationError):
        ProfileSynthesisService.generate_futuristic_profile(username="!!!")


async def test_workspace_context_synthesis_preserves_marked_blocks(tmp_path: Path) -> None:
    ws = tmp_path / "workspace"
    ws.mkdir()
    (ws / "README.md").write_text("# Demo App\nFast automation.", encoding="utf-8")
    (ws / "pyproject.toml").write_text("[project]\nname = 'demo'\n", encoding="utf-8")
    (ws / "main.py").write_text("print('hi')\n", encoding="utf-8")
    (ws / "node_modules").mkdir()
    (ws / "node_modules" / "package.json").write_text("{}", encoding="utf-8")

    cfg = RuntimeConfigState(
        BridgeSettings(
            GITHUB_TOKEN="github_pat_fake_test_token",
            ALLOWED_REPO_ROOTS=str(tmp_path),
            CONTEXT_MAX_FILES=50,
        )
    )
    mock_gh = AsyncMock()
    mock_gh.get_file_contents.return_value = (
        "# old\n<!-- BEGIN:CUSTOM -->\nKeep me intact!\n<!-- END:CUSTOM -->\n",
        "abc123",
    )

    svc = ProfileSynthesisService(cfg, mock_gh)
    res = await svc.synthesize_workspace_context(workspace_path=str(ws), username="octocat")
    assert res.files_considered == 2
    assert "README.md" in res.context_files
    assert "pyproject.toml" in res.context_files
    assert "py" in res.languages
    assert res.preserved_block_names == ["CUSTOM"]
    assert "Keep me intact!" in res.suggested_readme

    # Outside allowed roots blocked
    outside = tmp_path.parent
    with pytest.raises(PathContainmentError):
        await svc.synthesize_workspace_context(workspace_path=str(outside), username="octocat")
