from __future__ import annotations

import time
from pathlib import Path

import pytest

from github_bridge.core.errors import (
    PathContainmentError,
    PreviewTokenError,
    SafetyViolationError,
    ValidationError,
)
from github_bridge.core.safety import (
    PathGuard,
    PreviewTokenStore,
    redact_secrets,
    sanitize_remote_url,
    validate_repo_name,
    validate_username,
)


def test_preview_token_issue_consume_and_single_use() -> None:
    store = PreviewTokenStore(ttl_seconds=60)
    receipt = store.issue("git.commit", {"paths": ["README.md"], "message": "docs"})
    assert receipt.preview_token
    assert receipt.action == "git.commit"

    params = store.consume(receipt.preview_token, "git.commit")
    assert params == {"paths": ["README.md"], "message": "docs"}

    # Replay must fail
    with pytest.raises(PreviewTokenError):
        store.consume(receipt.preview_token, "git.commit")


def test_preview_token_action_mismatch_and_expiry() -> None:
    store = PreviewTokenStore(ttl_seconds=60)
    receipt = store.issue("git.push", {"branch": "feat/x"})
    with pytest.raises(PreviewTokenError, match="action mismatch"):
        store.consume(receipt.preview_token, "git.pull")

    short_store = PreviewTokenStore(ttl_seconds=0)
    expired = short_store.issue("git.pull", {"branch": "main"})
    time.sleep(0.01)
    with pytest.raises(PreviewTokenError, match="expired"):
        short_store.consume(expired.preview_token, "git.pull")


def test_path_guard_containment_and_traversal(tmp_path: Path) -> None:
    allowed_root = tmp_path / "allowed"
    repo = allowed_root / "demo"
    (repo / ".git").mkdir(parents=True)

    outside = tmp_path / "outside"
    (outside / ".git").mkdir(parents=True)

    assert PathGuard.resolve_git_repo(str(repo), [allowed_root]) == repo.resolve()

    with pytest.raises(PathContainmentError):
        PathGuard.resolve_git_repo(str(outside), [allowed_root])

    with pytest.raises(SafetyViolationError, match="Implicit staging"):
        PathGuard.validate_repo_relative_paths(repo, ["."])

    with pytest.raises(SafetyViolationError, match="escapes repository"):
        PathGuard.validate_repo_relative_paths(repo, ["../outside/secret.txt"])

    assert PathGuard.validate_repo_relative_paths(repo, ["src/app.py"]) == ["src/app.py"]


def test_screenshot_url_and_output_containment(tmp_path: Path) -> None:
    assert PathGuard.validate_screenshot_url("http://127.0.0.1:5173") == "http://127.0.0.1:5173"
    with pytest.raises(ValidationError):
        PathGuard.validate_screenshot_url("file:///etc/passwd")
    with pytest.raises(ValidationError):
        PathGuard.validate_screenshot_url("javascript:alert(1)")

    shots_dir = tmp_path / "shots"
    out = PathGuard.resolve_screenshot_output("sub/a.png", shots_dir, enforce_containment=True)
    assert shots_dir.resolve() in out.parents

    with pytest.raises(PathContainmentError):
        PathGuard.resolve_screenshot_output("../../escape.png", shots_dir, enforce_containment=True)


def test_secret_redaction_and_validators() -> None:
    assert sanitize_remote_url("https://alice:ghp_secret123@github.com/a/b.git") == (
        "https://[REDACTED]@github.com/a/b.git"
    )
    redacted = redact_secrets("token=github_pat_abcDEF_12345 and ghs_xyz987")
    assert "github_pat_" not in redacted
    assert "ghs_xyz" not in redacted
    assert "[REDACTED_TOKEN]" in redacted

    assert validate_repo_name("octo/demo") == "octo/demo"
    with pytest.raises(ValidationError):
        validate_repo_name("invalid-repo")

    assert validate_username("octo-cat") == "octo-cat"
    with pytest.raises(ValidationError):
        validate_username("bad/user")
