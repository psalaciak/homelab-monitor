"""Minimal asynchronous client for the Proxmox VE REST API."""

from __future__ import annotations

import asyncio
import json
import ssl
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen


class PveApiError(RuntimeError):
    """The Proxmox VE API could not be called successfully."""


class PveApiProvider:
    def __init__(
        self, base_url: str, api_token_id: str, api_token_secret: str, verify_tls: bool = True
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._authorization = f"PVEAPIToken={api_token_id}={api_token_secret}"
        self._ssl_context = None if verify_tls else ssl._create_unverified_context()

    async def get(self, path: str) -> dict[str, Any]:
        return await asyncio.to_thread(self._get_sync, path)

    async def nodes(self) -> list[dict[str, Any]]:
        payload = await self.get("/api2/json/nodes")
        data = payload.get("data")
        if not isinstance(data, list):
            raise PveApiError("Proxmox response did not contain a node list.")
        return data

    async def node_status(self, node_name: str) -> dict[str, Any]:
        payload = await self.get(f"/api2/json/nodes/{quote(node_name, safe='')}/status")
        data = payload.get("data")
        if not isinstance(data, dict):
            raise PveApiError(f"Proxmox response for node {node_name!r} did not contain status data.")
        return data

    async def node_disks(self, node_name: str) -> list[dict[str, Any]]:
        payload = await self.get(f"/api2/json/nodes/{quote(node_name, safe='')}/disks/list")
        data = payload.get("data")
        if not isinstance(data, list):
            raise PveApiError(f"Proxmox response for node {node_name!r} did not contain a disk list.")
        return [disk for disk in data if isinstance(disk, dict)]

    async def disk_smart(self, node_name: str, device: str) -> dict[str, Any]:
        path = f"/api2/json/nodes/{quote(node_name, safe='')}/disks/smart?{urlencode({'disk': device})}"
        payload = await self.get(path)
        data = payload.get("data")
        if not isinstance(data, dict):
            raise PveApiError(f"Proxmox SMART response for {device!r} did not contain data.")
        return data

    def _get_sync(self, path: str) -> dict[str, Any]:
        request = Request(
            f"{self._base_url}{path}", headers={"Authorization": self._authorization, "Accept": "application/json"}
        )
        try:
            with urlopen(request, timeout=15, context=self._ssl_context) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (HTTPError, URLError, TimeoutError, ValueError) as exc:
            raise PveApiError(f"Proxmox API request to {path} failed: {exc}") from exc
        if not isinstance(payload, dict):
            raise PveApiError(f"Proxmox API request to {path} returned an invalid JSON document.")
        return payload
