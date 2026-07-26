"""Readiness endpoint based on the most recent collector states."""

from typing import Any

from fastapi import APIRouter, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel

router = APIRouter(tags=["system"])


class ReadinessResponse(BaseModel):
    status: str
    collectors: dict[str, Any]


@router.get("/ready", response_model=ReadinessResponse)
async def readiness(request: Request) -> ReadinessResponse | JSONResponse:
    data, _ = await request.app.state.application.cache.snapshot()
    collectors = data.get("collectors", {})
    degraded = any(value.get("status") == "error" for value in collectors.values())
    payload = ReadinessResponse(status="degraded" if degraded else "ready", collectors=collectors)
    if degraded:
        return JSONResponse(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, content=payload.model_dump())
    return payload
