from __future__ import annotations

import hmac
import secrets
import time
from typing import Iterable
from urllib.parse import urlparse

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response
from starlette.types import ASGIApp

_MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1", "[::1]"}


def _extract_hostname(host_header: str) -> str:
    value = host_header.strip().lower()
    if value.startswith("["):
        end = value.find("]")
        return value[: end + 1] if end != -1 else value
    return value.split(":", 1)[0]


class LocalhostSecurityMiddleware(BaseHTTPMiddleware):
    """Protects the local server against DNS rebinding and cross-site localhost requests."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        csrf_token: str,
        allow_test_hosts: bool = False,
        extra_allowed_hosts: Iterable[str] = (),
    ) -> None:
        super().__init__(app)
        self._csrf_token = csrf_token
        self._allowed_hosts = set(_LOOPBACK_HOSTS)
        if allow_test_hosts:
            self._allowed_hosts.add("testserver")
        for host in extra_allowed_hosts:
            self._allowed_hosts.add(host.strip().lower())

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = request.headers.get("X-Request-ID") or f"req_{secrets.token_hex(8)}"
        request.state.request_id = request_id
        started = time.perf_counter()

        host_header = request.headers.get("host", "")
        hostname = _extract_hostname(host_header)
        if hostname not in self._allowed_hosts:
            return JSONResponse(
                status_code=403,
                content={
                    "error": {
                        "code": "HOST_NOT_ALLOWED",
                        "message": f"Host '{host_header}' is not permitted on this local-only server.",
                        "details": {"host": host_header},
                        "recovery": "Access the console via http://127.0.0.1 or http://localhost.",
                        "request_id": request_id,
                    }
                },
                headers={"X-Request-ID": request_id},
            )

        if request.url.path.startswith("/api/") and request.method.upper() in _MUTATING_METHODS:
            origin = request.headers.get("origin")
            if origin:
                parsed = urlparse(origin)
                origin_host = (parsed.hostname or "").lower()
                if origin_host not in self._allowed_hosts and f"[{origin_host}]" not in self._allowed_hosts:
                    return JSONResponse(
                        status_code=403,
                        content={
                            "error": {
                                "code": "ORIGIN_NOT_ALLOWED",
                                "message": f"Cross-origin request from '{origin}' blocked.",
                                "details": {"origin": origin},
                                "recovery": "Only same-host localhost origins are permitted.",
                                "request_id": request_id,
                            }
                        },
                        headers={"X-Request-ID": request_id},
                    )

            provided_csrf = request.headers.get("X-Bridge-CSRF", "")
            if not provided_csrf or not hmac.compare_digest(provided_csrf, self._csrf_token):
                return JSONResponse(
                    status_code=403,
                    content={
                        "error": {
                            "code": "CSRF_TOKEN_INVALID",
                            "message": "Missing or invalid X-Bridge-CSRF header.",
                            "details": {},
                            "recovery": "Refresh the page to re-bootstrap your local session CSRF token.",
                            "request_id": request_id,
                        }
                    },
                    headers={"X-Request-ID": request_id},
                )

        response = await call_next(request)
        elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Response-Time-Ms"] = str(elapsed_ms)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        return response
