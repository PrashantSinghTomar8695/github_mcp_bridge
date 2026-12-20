from __future__ import annotations

import base64
import re
from typing import Any, Optional
from urllib.parse import quote

from github_bridge.core.config import RuntimeConfigState
from github_bridge.core.errors import NotFoundError, ValidationError
from github_bridge.core.models import (
    AuthStatusResult,
    CurrentProfileFields,
    ProfileUpdatePreview,
    ProfileUpdateResult,
    PullRequestPreview,
    PullRequestResult,
    PullRequestSummary,
    ReadmeCurrentResult,
    ReadmePreviewResult,
    ReadmeWriteResult,
    ReleaseDraftNotes,
    ReleasePreview,
    ReleaseResult,
    ReleaseSummary,
    RepoCreatePreview,
    RepoCreateResult,
    RepoFilePreview,
    RepoFileWriteResult,
    RepoMetaPreview,
    RepoMetaResult,
    RepoValidationResult,
    WorkflowRunSummary,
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
            description=data.get("description"),
            topics=list(data.get("topics") or []),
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
            base_sha=sha,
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
        *,
        expected_sha: Optional[str] = None,
        use_expected_sha: bool = False,
    ) -> ReadmeWriteResult:
        repo = profile_repo_for(username)
        if use_expected_sha:
            sha = expected_sha
        else:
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

    # ---------- Repo Create, Metadata & File Write (#3) ----------

    @staticmethod
    def preview_create_repo(
        *, name: str, description: str = "", private: bool = True, auto_init: bool = False
    ) -> RepoCreatePreview:
        cleaned = name.strip()
        if not re.fullmatch(r"[A-Za-z0-9._-]{1,100}", cleaned):
            raise ValidationError("Invalid repository name (letters, digits, '.', '_', '-').")
        vis = "private" if private else "PUBLIC"
        return RepoCreatePreview(
            name=cleaned,
            description=description.strip(),
            private=private,
            auto_init=auto_init,
            warning=f"Creates a new {vis} GitHub repository '{cleaned}' under your authenticated account.",
        )

    async def execute_create_repo(
        self, *, name: str, description: str = "", private: bool = True, auto_init: bool = False
    ) -> RepoCreateResult:
        data = await self._client.request(
            "POST",
            "/user/repos",
            json={
                "name": name,
                "description": description,
                "private": private,
                "auto_init": auto_init,
            },
        )
        return RepoCreateResult(
            repository=str(data.get("full_name") or name),
            url=data.get("html_url"),
            clone_url=data.get("clone_url"),
            private=bool(data.get("private", private)),
            default_branch=data.get("default_branch"),
        )

    async def preview_update_repo_meta(
        self,
        repository: Optional[str],
        *,
        description: Optional[str] = None,
        topics: Optional[list[str]] = None,
    ) -> RepoMetaPreview:
        repo = validate_repo_name(repository, self._config.github_default_repo)
        if description is None and topics is None:
            raise ValidationError("Provide description and/or topics to update.")
        clean_topics = (
            [re.sub(r"[^a-z0-9-]", "-", t.strip().lower()).strip("-") for t in topics if t.strip()]
            if topics is not None
            else None
        )
        if clean_topics is not None:
            clean_topics = [t for t in dict.fromkeys(clean_topics) if t][:20]
        current = await self._client.request("GET", f"/repos/{repo}")
        return RepoMetaPreview(
            repository=repo,
            current_description=current.get("description"),
            new_description=description,
            current_topics=list(current.get("topics") or []),
            new_topics=clean_topics,
            warning=f"Updates repository metadata on {repo}.",
        )

    async def execute_update_repo_meta(
        self,
        repository: str,
        *,
        description: Optional[str] = None,
        topics: Optional[list[str]] = None,
    ) -> RepoMetaResult:
        final_desc: Optional[str] = None
        final_topics: list[str] = []
        if description is not None:
            res = await self._client.request("PATCH", f"/repos/{repository}", json={"description": description})
            final_desc = res.get("description")
            final_topics = list(res.get("topics") or [])
        if topics is not None:
            t_res = await self._client.request("PUT", f"/repos/{repository}/topics", json={"names": topics})
            final_topics = list(t_res.get("names") or topics)
        return RepoMetaResult(repository=repository, description=final_desc, topics=final_topics)

    async def preview_repo_file_write(
        self,
        repository: Optional[str],
        path: str,
        new_content: str,
        message: str = "Update file",
        branch: Optional[str] = None,
    ) -> RepoFilePreview:
        repo = validate_repo_name(repository, self._config.github_default_repo)
        clean_path = path.strip().lstrip("/")
        if not clean_path or ".." in clean_path.split("/"):
            raise ValidationError("Invalid repository file path.")
        old, sha = await self.get_file_contents(repo, clean_path, branch)
        return RepoFilePreview(
            repository=repo,
            path=clean_path,
            exists=sha is not None,
            base_sha=sha,
            diff=unified_diff(old, new_content, clean_path),
            branch=branch,
            message=message.strip() or f"Update {clean_path}",
            warning=f"Commits '{clean_path}' directly to {repo} via GitHub Contents API.",
        )

    async def execute_repo_file_write(
        self,
        repository: str,
        path: str,
        new_content: str,
        message: str,
        branch: Optional[str] = None,
        expected_sha: Optional[str] = None,
    ) -> RepoFileWriteResult:
        target_branch = branch
        if not target_branch:
            target_branch = (await self._client.request("GET", f"/repos/{repository}")).get("default_branch")
        payload: dict[str, Any] = {
            "message": message,
            "content": base64.b64encode(new_content.encode("utf-8")).decode("ascii"),
            "branch": target_branch,
        }
        if expected_sha:
            payload["sha"] = expected_sha
        res = await self._client.request(
            "PUT", f"/repos/{repository}/contents/{quote(path, safe='/')}", json=payload
        )
        return RepoFileWriteResult(
            repository=repository,
            path=path,
            commit_sha=res.get("commit", {}).get("sha"),
            commit_url=res.get("commit", {}).get("html_url"),
        )

    # ---------- Pull Requests & GitHub Actions (#10) ----------

    async def list_pull_requests(
        self, repository: Optional[str] = None, state: str = "open"
    ) -> list[PullRequestSummary]:
        repo = validate_repo_name(repository, self._config.github_default_repo)
        raw = await self._client.request("GET", f"/repos/{repo}/pulls", params={"state": state, "per_page": 20})
        items = raw.get("data", []) if isinstance(raw, dict) else []
        return [
            PullRequestSummary(
                number=int(p["number"]),
                title=str(p.get("title", "")),
                state=str(p.get("state", state)),
                html_url=str(p.get("html_url", "")),
                head=str((p.get("head") or {}).get("ref", "")),
                base=str((p.get("base") or {}).get("ref", "")),
                user=(p.get("user") or {}).get("login"),
                draft=bool(p.get("draft", False)),
                updated_at=p.get("updated_at"),
            )
            for p in items
            if isinstance(p, dict)
        ]

    async def preview_create_pr(
        self,
        repository: Optional[str],
        *,
        title: str,
        head: str,
        base: Optional[str] = None,
        body: str = "",
        draft: bool = False,
    ) -> PullRequestPreview:
        repo = validate_repo_name(repository, self._config.github_default_repo)
        if not title.strip() or not head.strip():
            raise ValidationError("PR title and head branch are required.")
        target_base = (base or "").strip()
        if not target_base:
            target_base = str((await self._client.request("GET", f"/repos/{repo}")).get("default_branch") or "main")
        return PullRequestPreview(
            repository=repo,
            title=title.strip(),
            body=body,
            head=head.strip(),
            base=target_base,
            draft=draft,
            warning=f"Opens a {'draft ' if draft else ''}pull request on {repo} ({head.strip()} -> {target_base}).",
        )

    async def execute_create_pr(
        self, *, repository: str, title: str, head: str, base: str, body: str = "", draft: bool = False
    ) -> PullRequestResult:
        res = await self._client.request(
            "POST",
            f"/repos/{repository}/pulls",
            json={"title": title, "head": head, "base": base, "body": body, "draft": draft},
        )
        return PullRequestResult(
            number=int(res["number"]),
            title=str(res.get("title", title)),
            html_url=str(res.get("html_url", "")),
        )

    async def list_workflow_runs(self, repository: Optional[str] = None) -> list[WorkflowRunSummary]:
        repo = validate_repo_name(repository, self._config.github_default_repo)
        data = await self._client.request("GET", f"/repos/{repo}/actions/runs", params={"per_page": 15})
        runs = data.get("workflow_runs") or []
        return [
            WorkflowRunSummary(
                id=int(r["id"]),
                name=str(r.get("name") or r.get("display_title") or "Workflow"),
                status=r.get("status"),
                conclusion=r.get("conclusion"),
                head_branch=r.get("head_branch"),
                head_sha=r.get("head_sha"),
                html_url=str(r.get("html_url", "")),
                created_at=r.get("created_at"),
            )
            for r in runs
            if isinstance(r, dict)
        ]

    async def rerun_failed_jobs(self, repository: str, run_id: int) -> dict[str, Any]:
        await self._client.request("POST", f"/repos/{repository}/actions/runs/{run_id}/rerun-failed-jobs")
        return {"rerun_requested": True, "repository": repository, "run_id": run_id}

    # ---------- Releases & Tags (#13) ----------

    async def list_releases(self, repository: Optional[str] = None) -> list[ReleaseSummary]:
        repo = validate_repo_name(repository, self._config.github_default_repo)
        raw = await self._client.request("GET", f"/repos/{repo}/releases", params={"per_page": 15})
        items = raw.get("data", []) if isinstance(raw, dict) else []
        return [
            ReleaseSummary(
                id=int(r["id"]),
                tag_name=str(r.get("tag_name", "")),
                name=r.get("name"),
                draft=bool(r.get("draft", False)),
                prerelease=bool(r.get("prerelease", False)),
                html_url=str(r.get("html_url", "")),
                published_at=r.get("published_at") or r.get("created_at"),
            )
            for r in items
            if isinstance(r, dict)
        ]

    async def draft_release_notes(self, repository: Optional[str] = None) -> ReleaseDraftNotes:
        repo = validate_repo_name(repository, self._config.github_default_repo)
        releases = await self.list_releases(repo)
        latest_tag = releases[0].tag_name if releases else None
        commits: list[dict[str, Any]] = []
        if latest_tag:
            try:
                comp = await self._client.request("GET", f"/repos/{repo}/compare/{quote(latest_tag, safe='')}...HEAD")
                commits = list(comp.get("commits") or [])
            except NotFoundError:
                commits = []
        if not commits:
            raw = await self._client.request("GET", f"/repos/{repo}/commits", params={"per_page": 15})
            commits = list(raw.get("data", [])) if isinstance(raw, dict) else []
        bullets = [
            f"- {str((c.get('commit') or {}).get('message', '')).splitlines()[0]} (`{str(c.get('sha', ''))[:7]}`)"
            for c in commits[:20]
            if isinstance(c, dict)
        ]
        header = f"## What's Changed since `{latest_tag}`" if latest_tag else "## Initial Release"
        notes = f"{header}\n\n" + ("\n".join(bullets) or "- Initial release.")
        return ReleaseDraftNotes(
            repository=repo,
            latest_tag=latest_tag,
            commits_count=len(bullets),
            suggested_notes=notes,
        )

    def preview_create_release(
        self,
        repository: Optional[str],
        *,
        tag_name: str,
        name: Optional[str] = None,
        body: str = "",
        target_commitish: Optional[str] = None,
        draft: bool = False,
        prerelease: bool = False,
    ) -> ReleasePreview:
        repo = validate_repo_name(repository, self._config.github_default_repo)
        tag = tag_name.strip()
        if not tag or " " in tag:
            raise ValidationError("Valid tag_name (e.g. v0.2.0) is required.")
        return ReleasePreview(
            repository=repo,
            tag_name=tag,
            name=(name or tag).strip(),
            body=body,
            target_commitish=target_commitish.strip() if target_commitish else None,
            draft=draft,
            prerelease=prerelease,
            warning=f"Creates {'draft ' if draft else ''}GitHub Release '{tag}' on {repo}.",
        )

    async def execute_create_release(
        self,
        *,
        repository: str,
        tag_name: str,
        name: str,
        body: str = "",
        target_commitish: Optional[str] = None,
        draft: bool = False,
        prerelease: bool = False,
    ) -> ReleaseResult:
        payload: dict[str, Any] = {
            "tag_name": tag_name,
            "name": name,
            "body": body,
            "draft": draft,
            "prerelease": prerelease,
        }
        if target_commitish:
            payload["target_commitish"] = target_commitish
        res = await self._client.request("POST", f"/repos/{repository}/releases", json=payload)
        return ReleaseResult(
            id=int(res["id"]),
            tag_name=str(res.get("tag_name", tag_name)),
            html_url=str(res.get("html_url", "")),
        )
