"""Small in-memory cache shared by collectors and API routes."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from copy import deepcopy
from datetime import UTC, datetime
from typing import Any


class Cache:
    def __init__(self) -> None:
        self._data: dict[str, Any] = {}
        self._updated_at: datetime | None = None
        self._lock = asyncio.Lock()

    async def replace(self, values: Mapping[str, Any]) -> None:
        async with self._lock:
            self._data = deepcopy(dict(values))
            self._updated_at = datetime.now(UTC)

    async def snapshot(self) -> tuple[dict[str, Any], datetime | None]:
        async with self._lock:
            return deepcopy(self._data), self._updated_at

