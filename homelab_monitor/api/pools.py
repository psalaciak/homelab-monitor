"""Read-only ZFS pool endpoints."""

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

router = APIRouter(prefix="/api/v1", tags=["zfs"])


class ScrubResponse(BaseModel):
    state: str
    summary: str | None
    errors: int | None
    completed_at: str | None


class PoolResponse(BaseModel):
    name: str
    size: int
    used: int
    free: int
    capacity: int
    health: str
    scrub: ScrubResponse


@router.get("/pools", response_model=list[str])
async def pools(request: Request) -> list[str]:
    data, _ = await request.app.state.application.cache.snapshot()
    return sorted(data.get("zfs", {}).keys())


@router.get("/pool/{name}", response_model=PoolResponse)
async def pool(name: str, request: Request) -> PoolResponse:
    data, _ = await request.app.state.application.cache.snapshot()
    result = data.get("zfs", {}).get(name)
    if result is None:
        raise HTTPException(status_code=404, detail=f"ZFS pool '{name}' was not found.")
    return PoolResponse(**result)
