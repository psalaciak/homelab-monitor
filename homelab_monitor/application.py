"""Application services and lifecycle management."""

from __future__ import annotations

import asyncio
import logging
from contextlib import suppress

from homelab_monitor.cache import Cache
from homelab_monitor.collectors.zfs import ZfsCollector
from homelab_monitor.collectors.pve import PveCollector
from homelab_monitor.config import PveSettings, Settings
from homelab_monitor.providers.linux import LinuxCommandProvider
from homelab_monitor.providers.pve import PveApiProvider


class Application:
    """Dependency container and background-refresh owner."""

    def __init__(
        self,
        settings: Settings,
        cache: Cache,
        logger: logging.Logger,
        zfs_collector: ZfsCollector | None = None,
        pve_collector: PveCollector | None = None,
    ) -> None:
        self.settings = settings
        self.cache = cache
        self.logger = logger
        self.zfs_collector = zfs_collector or ZfsCollector(
            LinuxCommandProvider(), settings.zfs.ignore_pools
        )
        self.pve_collector = pve_collector or _build_pve_collector(settings.pve)
        self._refresh_task: asyncio.Task[None] | None = None

    async def start(self) -> None:
        await self.refresh()
        self._refresh_task = asyncio.create_task(self._refresh_loop(), name="status-cache-refresh")
        self.logger.info("HomeLab Monitor started")

    async def stop(self) -> None:
        if self._refresh_task:
            self._refresh_task.cancel()
            with suppress(asyncio.CancelledError):
                await self._refresh_task
        self.logger.info("HomeLab Monitor stopped")

    async def refresh(self) -> None:
        previous, _ = await self.cache.snapshot()
        collectors: dict[str, dict[str, str]] = {}
        payload: dict[str, object] = {}
        try:
            zfs = await self.zfs_collector.collect()
        except Exception:
            # A host without ZFS (or a temporary command failure) must not
            # make the complete monitoring API unavailable. Keep the last
            # valid snapshot and report the collector state to API consumers.
            self.logger.exception("ZFS collection failed")
            collectors["zfs"] = {"status": "error"}
            payload["zfs"] = previous.get("zfs", {})
        else:
            collectors["zfs"] = {"status": "ok"}
            payload["zfs"] = zfs

        if self.pve_collector is None:
            collectors["pve"] = {"status": "disabled"}
            payload["pve"] = {}
        else:
            try:
                payload["pve"] = await self.pve_collector.collect()
            except Exception:
                self.logger.exception("PVE collection failed")
                collectors["pve"] = {"status": "error"}
                payload["pve"] = previous.get("pve", {})
            else:
                collectors["pve"] = {"status": "ok"}
        await self.cache.replace({"collectors": collectors, **payload})

    async def _refresh_loop(self) -> None:
        while True:
            await asyncio.sleep(self.settings.cache.refresh_seconds)
            try:
                await self.refresh()
            except Exception:
                self.logger.exception("Background cache refresh failed")


def _build_pve_collector(settings: PveSettings) -> PveCollector | None:
    if not settings.enabled:
        return None
    assert settings.base_url and settings.api_token_id and settings.api_token_secret
    return PveCollector(
        PveApiProvider(settings.base_url, settings.api_token_id, settings.api_token_secret, settings.verify_tls)
    )
