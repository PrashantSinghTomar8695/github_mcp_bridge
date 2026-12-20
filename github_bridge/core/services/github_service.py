from __future__ import annotations

import base64
from typing import Any, Optional
from urllib.parse import quote

from github_bridge.core.config import RuntimeConfigState
from github_bridge.core.errors import NotFoundError, ValidationError
from github_bridge.core.models import (
    AuthStatusResult,
    CurrentProfileFields,
    ProfileUpdatePreview,
    ProfileUpdateResult,
    ReadmeCurrentResult,
    ReadmePreviewResult,
    ReadmeWriteResult,
    RepoValidationResult,
)
from github_bridge.core.safety import profile_repo_for, unified_diff, validate_repo_name
from github_bridge.infra.github_client import GitHubClient


class GitHubService:
    """Core service for GitHub identity, repository validation, profile metadata, and README operations."""

    def __init__(self, config: RuntimeConfigState, client: GitHubClient) -> None:
        self._config = config
        self._client = client

    async def auth_status(self) -> AuthStatusResult:
        user = await self._client.request("GET", "/user")
        rate = await self._client.request("GET", "/rate_limit")
        return AuthStatusResult(
            authenticated=True,
            login=user.get("login"),
            name=user.get("name"),
            profile_url=user.get("html_url"),
            avatar_url=user.get("avatar_url"),
            token_type="fine-grained PAT or GitHub App token (not introspectable)",
            permissions_note=(
                "GitHub does not provide a universal endpoint to enumerate every fine-grained PAT "
                "permission. Test required endpoints; inspect X-Accepted-GitHub-Permissions on failures."
            ),
            rate_limit=rate.get("rate", {}),
        )

    async def validate_repository(self, repository: Optional[str] = None) -> RepoValidationResult:
        repo = validate_repo_name(repository, self._config.github_default_repo)
        data = await self._client.request("GET", f"/repos/{repo}")
        return RepoValidationResult(
            repository=str(data.get("full_name") or repo),
            url=data.get("html_url"),
            private=data.get("private"),
            default_branch=data.get("default_branch"),
            permissions=data.get("permissions", {}),
            archived=data.get("archived"),
        )

    async def get_current_profile(self) -> CurrentProfileFields:
        user = await self._client.request("GET", "/user")
        return CurrentProfileFields(
            login=user.get("login"),
            bio=user.get("bio"),
            name=user.get("name"),
            location=user.get("location"),
            blog=user.get("blog"),
            company=user.get("company"),
            profile_url=user.get("html_url"),
        )

    @staticmethod
    def _extract_profile_fields(
        *,
        bio: Optional[str] = None,
        name: Optional[str] = None,
        location: Optional[str] = None,
        blog: Optional[str] = None,
        company: Optional[str] = None,
    ) -> dict[str, str]:
        fields = {
            k: v
            for k, v in {
                "bio": bio,
                "name": name,
                "location": location,
                "blog": blog,
                "company": company,
            }.items()
            if v is not None
        }
        if not fields:
            raise ValidationError("Provide at least one profile field.")
        return fields

    async def preview_profile_update(
        self,
        *,
        bio: Optional[str] = None,
        name: Optional[str] = None,
        location: Optional[str] = None,
        blog: Optional[str] = None,
        company: Optional[str] = None,
    ) -> ProfileUpdatePreview:
        fields = self._extract_profile_fields(
            bio=bio, name=name, location=location, blog=blog, company=company
        )
        current = await self._client.request("GET", "/user")
        before = {k: current.get(k) for k in fields}
        return ProfileUpdatePreview(
            dry_run=True,
            would_update=fields,
            current=before,
            warning=(
                "Public profile changes are externally visible. "
                "Re-run with dry_run=false and confirm=true to apply."
            ),
        )

    async def execute_profile_update(self, fields: dict[str, str]) -> ProfileUpdateResult:
        if not fields:
            raise ValidationError("Provide at least one profile field.")
        result = await self._client.request("PATCH", "/user", json=fields)
        return ProfileUpdateResult(
            updated={k: result.get(k) for k in fields},
            profile_url=result.get("html_url"),
        )

    async def get_file_contents(
        self, repo: str, path: str, branch: Optional[str] = None
    ) -> tuple[str, Optional[str]]:
        params = {"ref": branch} if branch else {}
        try:
            data = await self._client.request(
                "GET", f"/repos/{repo}/contents/{quote(path, safe='/')}", params=params
            )
            if data.get("type") != "file":
                raise ValidationError(f"{path} is not a file.")
            raw = base64.b64decode(data["content"]).decode("utf-8")
            return raw, data.get("sha")
        except NotFoundError:
            return "", None

    async def get_profile_readme(
        self, username: str, branch: Optional[str] = None
    ) -> ReadmeCurrentResult:
        repo = profile_repo_for(username)
        content, sha = await self.get_file_contents(repo, "README.md", branch)
        return ReadmeCurrentResult(
            repository=repo,
            path="README.md",
            exists=sha is not None,
            content=content,
            sha=sha,
            branch=branch,
        )

    async def preview_profile_readme(
        self,
        username: str,
        new_content: str,
        branch: Optional[str] = None,
        *,
        for_write: bool = False,
    ) -> ReadmePreviewResult:
        repo = profile_repo_for(username)
        old, sha = await self.get_file_contents(repo, "README.md", branch)
        diff = unified_diff(old, new_content, "README.md")
        warning = (
            "Public README change. Re-run with dry_run=false and confirm=true "
            "to commit via GitHub Contents API."
            if for_write
            else None
        )
        return ReadmePreviewResult(
            repository=repo,
            path="README.md",
            exists=sha is not None,
            diff=diff,
            new_content=new_content,
            branch=branch,
            warning=warning,
        )

    async def execute_profile_readme_write(
        self,
        username: str,
        new_content: str,
        message: str = "Update profile README",
        branch: Optional[str] = None,
    ) -> ReadmeWriteResult:
        repo = profile_repo_for(username)
        _, sha = await self.get_file_contents(repo, "README.md", branch)
        user = await self._client.request("GET", "/user")
        target_branch = branch
        if not target_branch:
            repo_data = await self._client.request("GET", f"/repos/{repo}")
            target_branch = repo_data.get("default_branch")
        payload: dict[str, Any] = {
            "message": message.strip() or "Update profile README",
            "content": base64.b64encode(new_content.encode("utf-8")).decode("ascii"),
            "branch": target_branch,
        }
        if sha:
            payload["sha"] = sha
        result = await self._client.request(
            "PUT", f"/repos/{repo}/contents/README.md", json=payload
        )
        return ReadmeWriteResult(
            updated=True,
            repository=repo,
            path="README.md",
            commit_sha=result.get("commit", {}).get("sha"),
            commit_url=result.get("commit", {}).get("html_url"),
            profile_url=user.get("html_url"),
        )

    async def check_branch_protection(self, repo: str, branch: str) -> dict[str, Any]:
        if not self._config.github_token:
            return {"checked": False, "result": "unknown"}
        try:
            data = await self._client.request(
                "GET", f"/repos/{repo}/branches/{quote(branch, safe='')}/protection"
            )
            return {
                "checked": True,
                "protected": True,
                "required_status_checks": bool(data.get("required_status_checks")),
            }
        except Exception as exc:
            return {
                "checked": True,
                "result": "not_visible_or_unprotected",
                "detail": str(exc)[:240],
            }
