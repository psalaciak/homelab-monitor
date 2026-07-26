"""Read-only Proxmox VE endpoints."""

from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel

router = APIRouter(prefix="/api/v1", tags=["pve"])


class PveResponse(BaseModel):
    nodes: dict[str, dict[str, Any]]


@router.get("/pve", response_model=PveResponse)
async def pve(request: Request) -> PveResponse:
    data, _ = await request.app.state.application.cache.snapshot()
    return PveResponse(nodes=data.get("pve", {}))
