from __future__ import annotations

from typing import Any, Optional

import httpx

from github_bridge.core.config import RuntimeConfigState
from github_bridge.core.errors import (
    AuthenticationError,
    ExternalServiceError,
    NotFoundError,
    PermissionDeniedError,
    RateLimitError,
    ValidationError,
)
from github_bridge.core.safety import redact_secrets


class GitHubClient:
    """Async GitHub REST API client backed by connection-pooled httpx.AsyncClient."""

    def __init__(
        self,
        config: RuntimeConfigState,
        client: Optional[httpx.AsyncClient] = None,
    ) -> None:
        self._config = config
        self._external_client = client
        self._owned_client: Optional[httpx.AsyncClient] = None

    async def startup(self) -> None:
        if self._external_client is None and self._owned_client is None:
            self._owned_client = httpx.AsyncClient(timeout=30.0)

    async def shutdown(self) -> None:
        if self._owned_client is not None:
            await self._owned_client.aclose()
            self._owned_client = None

    def _headers(self) -> dict[str, str]:
        token = self._config.github_token
        if not token:
            raise ValidationError(
                "GITHUB_TOKEN is not set. Configure it in the process environment, .env, or Settings.",
                recovery="Set GITHUB_TOKEN in .env or enter a temporary session token in Settings.",
            )
        return {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "Authorization": f"Bearer {token}",
        }

    def _parse_response(self, response: httpx.Response) -> dict[str, Any]:
        if response.status_code == 204:
            return {"ok": True, "status": 204}
        try:
            data = response.json()
        except ValueError:
            data = {"message": response.text[:1000]}

        if response.status_code >= 400:
            raw_msg = (
                data.get("message", "GitHub API request failed")
                if isinstance(data, dict)
                else str(data)
            )
            message = redact_secrets(str(raw_msg))
            accepted_perms = response.headers.get("X-Accepted-GitHub-Permissions")
            details: dict[str, Any] = {"http_status": response.status_code}
            if accepted_perms:
                details["accepted_github_permissions"] = accepted_perms

            if response.status_code == 401:
                raise AuthenticationError(
                    f"GitHub API 401: {message}",
                    details=details,
                    recovery="Verify GITHUB_TOKEN is valid, unexpired, and authorized for SSO if required.",
                )
            if response.status_code == 403 and response.headers.get("X-RateLimit-Remaining") == "0":
                raise RateLimitError(
                    "GitHub API 403: GitHub API rate limit exceeded; retry after reset.",
                    details={**details, "rate_limit_reset": response.headers.get("X-RateLimit-Reset")},
                    recovery="Wait for the GitHub API rate limit window to reset before retrying.",
                )
            if response.status_code == 429:
                raise RateLimitError(
                    f"GitHub API 429: {message}",
                    details=details,
                    recovery="Wait briefly and retry the GitHub API request.",
                )
            if response.status_code == 403:
                raise PermissionDeniedError(
                    f"GitHub API 403: {message}",
                    details=details,
                    recovery="Check fine-grained PAT repository selection and permissions.",
                )
            if response.status_code == 404:
                raise NotFoundError(
                    f"GitHub API 404: {message}",
                    details=details,
                    recovery="Confirm the repository/resource exists and the token has access.",
                )
            raise ExternalServiceError(f"GitHub API {response.status_code}: {message}", details=details)

        return data if isinstance(data, dict) else {"data": data}

    async def request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        headers = self._headers()
        url = f"{self._config.github_api_url}{path}"
        try:
            client = self._external_client or self._owned_client
            if client is not None:
                response = await client.request(method, url, headers=headers, **kwargs)
            else:
                async with httpx.AsyncClient(timeout=30.0) as ephemeral:
                    response = await ephemeral.request(method, url, headers=headers, **kwargs)
        except httpx.HTTPError as exc:
            raise ExternalServiceError(
                f"GitHub network error: {redact_secrets(str(exc))}",
                recovery="Check network connectivity and GITHUB_API_URL configuration.",
            ) from exc
        return self._parse_response(response)
