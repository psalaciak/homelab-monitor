"""Application services and lifecycle management."""

from __future__ import annotations

import asyncio
import logging
from contextlib import suppress
from datetime import UTC, datetime
from typing import Any

from homelab_monitor.cache import Cache
from homelab_monitor.collectors.pve import PveCollector
from homelab_monitor.collectors.truenas import TruenasCollector
from homelab_monitor.collectors.zfs import ZfsCollector
from homelab_monitor.config import PveSettings, Settings, TruenasSettings
from homelab_monitor.providers.linux import LinuxCommandProvider
from homelab_monitor.providers.pve import (
    PveApiProvider,
    PveHostMetricsFileProvider,
    PveHostMetricsProvider,
)
from homelab_monitor.providers.truenas import TruenasProvider


class Application:
    """Dependency container and background-refresh owner."""

    def __init__(
        self,
        settings: Settings,
        cache: Cache,
        logger: logging.Logger,
        zfs_collector: ZfsCollector | None = None,
        pve_collector: PveCollector | None = None,
        truenas_collector: TruenasCollector | None = None,
    ) -> None:
        self.settings = settings
        self.cache = cache
        self.logger = logger
        self.zfs_collector = zfs_collector or ZfsCollector(
            LinuxCommandProvider(), settings.zfs.ignore_pools
        )
        self.pve_collector = pve_collector or _build_pve_collector(settings.pve)
        self.truenas_collector = truenas_collector or _build_truenas_collector(
            settings.truenas, settings.zfs.ignore_pools
        )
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
        zfs_result, pve_result, truenas_result = await asyncio.gather(
            self._collect_zfs(previous),
            self._collect_pve(previous),
            self._collect_truenas(previous),
        )
        zfs_status, zfs = zfs_result
        pve_status, pve = pve_result
        truenas_status, truenas = truenas_result
        await self.cache.replace(
            {
                "collectors": {
                    "zfs": {"status": zfs_status},
                    "pve": {"status": pve_status},
                    "truenas": {"status": truenas_status},
                },
                "zfs": zfs,
                "pve": pve,
                "truenas": truenas,
            }
        )

    async def _collect_zfs(self, previous: dict[str, object]) -> tuple[str, dict[str, Any]]:
        try:
            zfs = await self.zfs_collector.collect()
        except Exception:
            # A host without ZFS (or a temporary command failure) must not
            # make the complete monitoring API unavailable. Keep the last
            # valid snapshot and report the collector state to API consumers.
            self.logger.exception("ZFS collection failed")
            return "error", _dict_or_empty(previous.get("zfs"))
        else:
            return "ok", zfs

    async def _collect_pve(self, previous: dict[str, object]) -> tuple[str, dict[str, Any]]:
        if self.pve_collector is None:
            return "disabled", {}
        try:
            pve = await self.pve_collector.collect()
        except Exception:
            self.logger.exception("PVE collection failed")
            return "error", _dict_or_empty(previous.get("pve"))
        return "ok", pve

    async def _collect_truenas(self, previous: dict[str, object]) -> tuple[str, dict[str, object]]:
        if self.truenas_collector is None:
            return "disabled", _truenas_payload("disabled")
        try:
            data = await self.truenas_collector.collect()
        except Exception as exc:
            self.logger.exception("TrueNAS collection failed")
            old = previous.get("truenas")
            payload = dict(old) if isinstance(old, dict) else _truenas_payload("error")
            payload.update(status="error", error=str(exc) or type(exc).__name__)
            return "error", payload
        return "ok", {
            **data,
            "status": "ok",
            "last_updated": datetime.now(UTC).isoformat(),
            "error": None,
        }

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
    host_metrics_file = settings.host_metrics_file
    if host_metrics_file:
        return PveCollector(
            PveApiProvider(
                settings.base_url,
                settings.api_token_id,
                settings.api_token_secret,
                settings.verify_tls,
            ),
            host_metrics_file=PveHostMetricsFileProvider(host_metrics_file),
        )
    return PveCollector(
        PveApiProvider(settings.base_url, settings.api_token_id, settings.api_token_secret, settings.verify_tls),
        PveHostMetricsProvider(),
    )


def _build_truenas_collector(
    settings: TruenasSettings, ignore_pools: tuple[str, ...]
) -> TruenasCollector | None:
    if not settings.enabled:
        return None
    assert settings.base_url and settings.api_key
    provider = TruenasProvider(
        settings.base_url,
        settings.api_key,
        settings.verify_tls,
        settings.timeout_seconds,
    )
    return TruenasCollector(provider, ignore_pools)


def _truenas_payload(status: str) -> dict[str, object]:
    return {
        "status": status,
        "pools": [],
        "disks": [],
        "scrubs": [],
        "alerts": [],
        "last_updated": None,
        "error": None,
    }


def _dict_or_empty(value: object) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}
