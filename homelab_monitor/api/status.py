"""Aggregate status endpoint for Home Assistant and other consumers."""

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel

router = APIRouter(prefix="/api/v1", tags=["status"])


class StatusResponse(BaseModel):
    generated_at: datetime | None
    collectors: dict[str, Any]
    zfs: dict[str, Any]
    pve: dict[str, Any]
    truenas: dict[str, Any]


@router.get("/status", response_model=StatusResponse)
async def status(request: Request) -> StatusResponse:
    application = request.app.state.application
    data, updated_at = await application.cache.snapshot()
    return StatusResponse(
        generated_at=updated_at,
        collectors=data.get("collectors", {}),
        zfs=data.get("zfs", {}),
        pve=data.get("pve", {}),
        truenas=data.get("truenas", {}),
    )
