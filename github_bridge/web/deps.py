from __future__ import annotations

from typing import Any

from fastapi import Request

from github_bridge.core.container import BridgeContainer
from github_bridge.core.errors import SafetyViolationError
from github_bridge.web.schemas import ConfirmExecuteRequest


def get_container(request: Request) -> BridgeContainer:
    return request.app.state.container


def get_request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "unknown")


def get_csrf_token(request: Request) -> str:
    return request.app.state.csrf_token


def consume_confirmed(
    container: BridgeContainer,
    body: ConfirmExecuteRequest,
    action: str,
    message: str,
) -> dict[str, Any]:
    if not body.confirm:
        raise SafetyViolationError(
            message,
            recovery="Check the confirmation box in the modal after reviewing the preview.",
        )
    return container.preview_tokens.consume(body.preview_token, action)
