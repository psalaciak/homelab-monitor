"""ZFS pool collector."""

from __future__ import annotations

from collections.abc import Iterable

from homelab_monitor.parsers.zpool import ZpoolRecord, parse_zpool_list
from homelab_monitor.parsers.zpool_status import parse_scrub_status
from homelab_monitor.providers.linux import LinuxCommandProvider


class ZfsCollector:
    """Collect a concise, stable snapshot of all visible ZFS pools."""

    _COMMAND = ("zpool", "list", "-H", "-p", "-o", "name,size,alloc,free,cap,health")

    def __init__(self, provider: LinuxCommandProvider, ignore_pools: Iterable[str] = ()) -> None:
        self._provider = provider
        self._ignore_pools = frozenset(ignore_pools)

    async def collect(self) -> dict[str, dict[str, object]]:
        output = await self._provider.run(*self._COMMAND)
        records = parse_zpool_list(output)
        pools: dict[str, dict[str, object]] = {}
        for record in records:
            if record.name in self._ignore_pools:
                continue
            status_output = await self._provider.run("zpool", "status", "-p", record.name)
            pools[record.name] = _serialize(record, parse_scrub_status(status_output))
        return pools


def _serialize(record: ZpoolRecord, scrub: dict[str, str | int | None]) -> dict[str, object]:
    return {
        "name": record.name,
        "size": record.size,
        "used": record.used,
        "free": record.free,
        "capacity": record.capacity,
        "health": record.health,
        "scrub": scrub,
    }
