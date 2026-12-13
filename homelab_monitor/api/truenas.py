"""Read-only TrueNAS status endpoint."""

from typing import Any

from fastapi import APIRouter, Request

router = APIRouter(prefix="/api/v1", tags=["truenas"])


@router.get("/truenas", response_model=dict[str, Any])
async def truenas(request: Request) -> dict[str, Any]:
    data, _ = await request.app.state.application.cache.snapshot()
    return data.get(
        "truenas",
        {
            "status": "disabled",
            "pools": [],
            "disks": [],
            "scrubs": [],
            "alerts": [],
            "last_updated": None,
            "error": None,
        },
    )
