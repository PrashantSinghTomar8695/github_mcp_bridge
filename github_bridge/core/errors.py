from __future__ import annotations

from typing import Any, Optional


class BridgeError(Exception):
    """Base domain exception with structured metadata for HTTP and MCP adapters."""

    code: str = "BRIDGE_ERROR"
    status_code: int = 400
    is_value_error: bool = False

    def __init__(
        self,
        message: str,
        *,
        code: Optional[str] = None,
        status_code: Optional[int] = None,
        details: Optional[dict[str, Any]] = None,
        recovery: Optional[str] = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code
        if status_code is not None:
            self.status_code = status_code
        self.details = details or {}
        self.recovery = recovery

    def to_payload(self, request_id: Optional[str] = None) -> dict[str, Any]:
        return {
            "error": {
                "code": self.code,
                "message": self.message,
                "details": self.details,
                "recovery": self.recovery,
                "request_id": request_id,
            }
        }


class ValidationError(BridgeError):
    code = "VALIDATION_ERROR"
    status_code = 400
    is_value_error = True


class AuthenticationError(BridgeError):
    code = "GITHUB_AUTH_ERROR"
    status_code = 401


class PermissionDeniedError(BridgeError):
    code = "GITHUB_PERMISSION_DENIED"
    status_code = 403


class PathContainmentError(BridgeError):
    code = "PATH_OUTSIDE_ALLOWED_ROOTS"
    status_code = 403
    is_value_error = True


class NotFoundError(BridgeError):
    code = "NOT_FOUND"
    status_code = 404


class SafetyViolationError(BridgeError):
    code = "SAFETY_GUARD_BLOCKED"
    status_code = 409
    is_value_error = True


class PreviewTokenError(BridgeError):
    code = "INVALID_PREVIEW_TOKEN"
    status_code = 409


class GitConflictError(BridgeError):
    code = "GIT_CONFLICT"
    status_code = 409


class RateLimitError(BridgeError):
    code = "GITHUB_RATE_LIMIT"
    status_code = 429


class ExternalServiceError(BridgeError):
    code = "EXTERNAL_SERVICE_ERROR"
    status_code = 502
