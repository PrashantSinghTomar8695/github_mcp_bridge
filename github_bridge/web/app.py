from __future__ import annotations

import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator, Optional

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from github_bridge.core.container import BridgeContainer, build_container
from github_bridge.core.errors import BridgeError
from github_bridge.core.safety import redact_secrets
from github_bridge.web.routers import audit, git, github, profile, screenshots, session
from github_bridge.web.security import LocalhostSecurityMiddleware

DEFAULT_STATIC_DIR = Path(__file__).resolve().parent / "static"


def create_app(
    container: Optional[BridgeContainer] = None,
    *,
    csrf_token: Optional[str] = None,
    allow_test_hosts: bool = False,
    static_dir: Optional[Path] = None,
) -> FastAPI:
    active_container = container or build_container()
    active_csrf = csrf_token or secrets.token_urlsafe(32)
    resolved_static = (static_dir or DEFAULT_STATIC_DIR).resolve()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        await active_container.startup()
        try:
            yield
        finally:
            await active_container.shutdown()

    app = FastAPI(
        title="GitHub Bridge Telemetry Console API",
        version=session.APP_VERSION,
        description="Local-first API for GitHub profile/README workflows, safe Git operations, and Playwright UI screenshots.",
        lifespan=lifespan,
    )
    app.state.container = active_container
    app.state.csrf_token = active_csrf

    app.add_middleware(
        LocalhostSecurityMiddleware,
        csrf_token=active_csrf,
        allow_test_hosts=allow_test_hosts,
    )

    @app.exception_handler(BridgeError)
    async def bridge_error_handler(request: Request, exc: BridgeError) -> JSONResponse:
        req_id = getattr(request.state, "request_id", None)
        return JSONResponse(status_code=exc.status_code, content=exc.to_payload(req_id))

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        req_id = getattr(request.state, "request_id", None)
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "REQUEST_VALIDATION_ERROR",
                    "message": "Invalid request payload.",
                    "details": {"errors": exc.errors()},
                    "recovery": "Verify all required fields and input formats.",
                    "request_id": req_id,
                }
            },
        )

    @app.exception_handler(Exception)
    async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
        req_id = getattr(request.state, "request_id", None)
        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": "INTERNAL_SERVER_ERROR",
                    "message": redact_secrets(str(exc)) or "Unexpected server error.",
                    "details": {},
                    "recovery": "Inspect server logs for details.",
                    "request_id": req_id,
                }
            },
        )

    api_prefix = "/api/v1"
    app.include_router(session.router, prefix=api_prefix)
    app.include_router(github.router, prefix=api_prefix)
    app.include_router(profile.router, prefix=api_prefix)
    app.include_router(git.router, prefix=api_prefix)
    app.include_router(screenshots.router, prefix=api_prefix)
    app.include_router(audit.router, prefix=api_prefix)

    assets_dir = resolved_static / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="spa-assets")

    @app.get("/{full_path:path}", include_in_schema=False, response_model=None)
    async def serve_spa(full_path: str) -> FileResponse | JSONResponse:
        if full_path.startswith("api/"):
            return JSONResponse(
                status_code=404,
                content={
                    "error": {
                        "code": "NOT_FOUND",
                        "message": f"API route '/{full_path}' not found.",
                        "details": {},
                        "recovery": None,
                        "request_id": None,
                    }
                },
            )
        candidate = (resolved_static / full_path).resolve()
        if (
            full_path
            and (candidate == resolved_static or resolved_static in candidate.parents)
            and candidate.is_file()
        ):
            return FileResponse(str(candidate))
        index_html = resolved_static / "index.html"
        if index_html.is_file():
            return FileResponse(str(index_html))
        return JSONResponse(
            status_code=503,
            content={
                "error": {
                    "code": "FRONTEND_NOT_BUILT",
                    "message": "Frontend static bundle not found.",
                    "details": {"expected_index": str(index_html)},
                    "recovery": "Run 'cd frontend && npm install && npm run build' to build the UI.",
                    "request_id": None,
                }
            },
        )

    return app


app = create_app()
