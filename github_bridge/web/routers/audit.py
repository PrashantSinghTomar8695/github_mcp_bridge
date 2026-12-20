from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query

from github_bridge.core.container import BridgeContainer
from github_bridge.web.deps import get_container
from github_bridge.web.schemas import AuditListResponse

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("", response_model=AuditListResponse)
async def list_audit_events(
    category: Optional[str] = Query(default=None),
    phase: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    container: BridgeContainer = Depends(get_container),
) -> AuditListResponse:
    items, total = await container.store.list_audit(
        category=category,
        phase=phase,
        status=status,
        search=search,
        limit=limit,
        offset=offset,
    )
    return AuditListResponse(items=items, total=total, limit=limit, offset=offset)
