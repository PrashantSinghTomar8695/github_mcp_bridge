from __future__ import annotations

from fastapi import Request

from github_bridge.core.container import BridgeContainer


def get_container(request: Request) -> BridgeContainer:
    return request.app.state.container


def get_request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "unknown")


def get_csrf_token(request: Request) -> str:
    return request.app.state.csrf_token
