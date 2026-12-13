"""Normalize read-only TrueNAS pool, disk, scrub, and alert data."""

from __future__ import annotations

import math
from typing import Any

from homelab_monitor.providers.truenas import TruenasProvider


class TruenasCollector:
    def __init__(self, provider: TruenasProvider, ignore_pools: tuple[str, ...] = ()) -> None:
        self._provider = provider
        self._ignore_pools = frozenset(ignore_pools)

    async def collect(self) -> dict[str, Any]:
        raw = await self._provider.snapshot()
        return parse_snapshot(raw, self._ignore_pools)


def parse_snapshot(raw: dict[str, Any], ignore_pools: frozenset[str] = frozenset()) -> dict[str, Any]:
    raw_pools = _dicts(raw.get("pools"))
    visible_pools = [pool for pool in raw_pools if _pool_name(pool) not in ignore_pools]
    pool_ids = {pool.get("id"): _pool_name(pool) for pool in visible_pools if pool.get("id") is not None}
    scrub_by_pool = _scrubs(_dicts(raw.get("scrubs")), visible_pools, pool_ids)

    pool_topology: dict[str, dict[str, Any]] = {}
    pools = []
    for pool in visible_pools:
        name = _pool_name(pool)
        topology = pool.get("topology")
        topology_index = _index_topology(topology, name)
        pool_topology.update(topology_index)
        scan = pool.get("scan") if isinstance(pool.get("scan"), dict) else {}
        scrub = dict(scrub_by_pool.get(name, {}))
        scrub.update(_scrub_history(scan))
        scrub_by_pool[name] = scrub
        size = _int_or_none(pool.get("size"))
        used = _int_or_none(pool.get("allocated"))
        free = _int_or_none(pool.get("free"))
        status_value = pool.get("status_code") or pool.get("status") or pool.get("status_detail")
        healthy = pool.get("healthy") if isinstance(pool.get("healthy"), bool) else None
        pools.append(
            {
                "name": name,
                "status": status_value if isinstance(status_value, str) else "UNKNOWN",
                "health": "healthy" if healthy is True else "unhealthy" if healthy is False else "unknown",
                "healthy": healthy,
                "size": size,
                "used": used,
                "free": free,
                "used_percent": round(used * 100 / size, 2) if size and used is not None else None,
                "errors": _pool_error_counts(pool, topology),
                "warning": pool.get("warning") if isinstance(pool.get("warning"), bool) else None,
                "topology": _serialize_topology(topology),
            }
        )

    disks = []
    for disk in _dicts(raw.get("disks")):
        name = _first_string(disk, "name", "devname", "device")
        topology_info = pool_topology.get(_device_key(name)) if name else None
        model = _first_string(disk, "model")
        is_virtual = bool(model and "qemu" in model.casefold())
        disks.append(
            {
                "name": name,
                "model": model,
                "size": _int_or_none(disk.get("size")),
                "serial": None if is_virtual else _first_string(disk, "serial", "serial_number"),
                "status": _first_string(disk, "status", "health") or (topology_info or {}).get("status"),
                "pool": _first_string(disk, "pool") or (topology_info or {}).get("pool"),
                "errors": _error_counts(disk, (topology_info or {}).get("source")),
                "smart": _smart_information(disk),
                "is_virtual": is_virtual,
            }
        )

    alerts = [_alert(alert) for alert in _dicts(raw.get("alerts")) if alert.get("dismissed") is not True]
    return {
        "pools": pools,
        "disks": disks,
        "scrubs": [scrub | {"pool": name} for name, scrub in scrub_by_pool.items()],
        "alerts": alerts,
    }


def _scrubs(
    entries: list[dict[str, Any]], pools: list[dict[str, Any]], pool_ids: dict[Any, str]
) -> dict[str, dict[str, Any]]:
    by_name = {_pool_name(pool): pool for pool in pools}
    result = {}
    for entry in entries:
        pool_name = entry.get("pool_name")
        if not isinstance(pool_name, str):
            pool_name = pool_ids.get(entry.get("pool"))
        if not pool_name or pool_name not in by_name:
            continue
        result[pool_name] = {
            "enabled": entry.get("enabled") if isinstance(entry.get("enabled"), bool) else None,
            "schedule": entry.get("schedule"),
            "last_state": None,
            "last_scrub_at": None,
            "progress_percent": None,
            "reported_percentage": None,
            "errors": None,
        }
    for name, pool in by_name.items():
        result.setdefault(
            name,
            {
                "enabled": None,
                "schedule": None,
                "last_state": None,
                "last_scrub_at": None,
                "progress_percent": None,
                "reported_percentage": None,
                "errors": None,
            },
        )
    return result


def _scrub_history(scan: dict[str, Any]) -> dict[str, Any]:
    state = scan.get("state")
    percentage = _float_or_none(scan.get("percentage"))
    progress = percentage
    if isinstance(state, str) and state.upper() == "FINISHED" and percentage != 100:
        progress = None
    errors = scan.get("errors")
    if errors is None:
        errors = scan.get("errors_found")
    return {
        "last_state": state,
        "last_scrub_at": scan.get("end_time") or scan.get("start_time"),
        "progress_percent": progress,
        "reported_percentage": percentage,
        "errors": _int_or_none(errors),
    }


def _index_topology(topology: Any, pool_name: str) -> dict[str, dict[str, Any]]:
    indexed: dict[str, dict[str, Any]] = {}

    def visit(value: Any) -> None:
        if isinstance(value, dict):
            identifiers = [value.get(key) for key in ("name", "path", "devname", "device", "disk")]
            status = _first_string(value, "status", "state")
            if status or value.get("stats") is not None:
                for identifier in identifiers:
                    key = _device_key(identifier)
                    if key:
                        indexed[key] = {"pool": pool_name, "status": status, "source": value}
            for child in value.values():
                visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)

    visit(topology)
    return indexed


def _serialize_topology(topology: Any) -> dict[str, list[dict[str, Any]]] | None:
    if not isinstance(topology, dict):
        return None

    def serialize_vdev(vdev: Any) -> dict[str, Any] | None:
        if not isinstance(vdev, dict):
            return None
        children = vdev.get("children")
        result = {
            "type": _first_string(vdev, "type") or "UNKNOWN",
            "name": _first_string(vdev, "name", "path", "devname", "device", "disk"),
            "status": _first_string(vdev, "status", "state"),
            "errors": _error_counts(vdev, vdev),
        }
        if isinstance(children, list):
            result["children"] = [item for child in children if (item := serialize_vdev(child)) is not None]
        return result

    serialized = {}
    for group in ("data", "log", "cache", "spare", "special", "dedup"):
        entries = topology.get(group)
        serialized[group] = [item for entry in entries if (item := serialize_vdev(entry)) is not None] if isinstance(entries, list) else []
    return serialized


def _error_counts(source: Any, fallback: Any = None) -> dict[str, int | None]:
    direct = source if isinstance(source, dict) else {}
    result = {}
    aliases = {
        "read": ("read_errors", "read_error", "read", "READ"),
        "write": ("write_errors", "write_error", "write", "WRITE"),
        "checksum": ("checksum_errors", "checksum_error", "checksum", "cksum", "CKSUM"),
    }
    for category, names in aliases.items():
        value = _first_int(direct, *names)
        if value is None and isinstance(fallback, dict):
            stats = fallback.get("stats")
            value = _first_int(stats, *names) if isinstance(stats, dict) else None
            if value is None:
                value = _first_int(fallback, *names)
        result[category] = value
    return result


def _pool_error_counts(pool: dict[str, Any], topology: Any) -> dict[str, int | None]:
    direct = _error_counts(pool)

    totals = {"read": 0, "write": 0, "checksum": 0}
    found = {"read": False, "write": False, "checksum": False}
    aliases = {
        "read": ("read_errors", "read_error", "read", "READ"),
        "write": ("write_errors", "write_error", "write", "WRITE"),
        "checksum": ("checksum_errors", "checksum_error", "checksum", "cksum", "CKSUM"),
    }

    def visit(value: Any) -> None:
        if isinstance(value, dict):
            stats = value.get("stats")
            children = value.get("children")
            is_leaf = not isinstance(children, (dict, list)) or not children
            if isinstance(stats, dict) and is_leaf:
                for category, names in aliases.items():
                    count = _first_int(stats, *names)
                    if count is not None:
                        totals[category] += count
                        found[category] = True
            for child in value.values():
                visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)

    visit(topology)
    return {
        key: direct[key] if direct[key] is not None else totals[key] if found[key] else None
        for key in totals
    }


def _smart_information(disk: dict[str, Any]) -> dict[str, Any] | None:
    result = {}
    for key in (
        "smart_status",
        "smart_enabled",
        "smart_support",
        "smart_capable",
        "togglesmart",
        "smart_test",
        "smart",
        "smart_data",
        "smart_info",
    ):
        if key in disk:
            result[key] = disk[key]
    return result or None


def _alert(alert: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": alert.get("id") or alert.get("uuid"),
        "level": alert.get("level"),
        "title": alert.get("klass") or alert.get("title") or alert.get("source"),
        "text": alert.get("text") or alert.get("formatted"),
        "created_at": alert.get("datetime") or alert.get("created_at"),
        "dismissed": alert.get("dismissed") if isinstance(alert.get("dismissed"), bool) else None,
        "active": True,
    }


def _dicts(value: Any) -> list[dict[str, Any]]:
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _pool_name(pool: dict[str, Any]) -> str:
    name = pool.get("name")
    return name if isinstance(name, str) else "unknown"


def _device_key(value: Any) -> str | None:
    if not isinstance(value, str) or not value:
        return None
    return value.rsplit("/", 1)[-1].casefold()


def _first_string(source: dict[str, Any], *keys: str) -> str | None:
    for key in keys:
        value = source.get(key)
        if isinstance(value, str) and value:
            return value
    return None


def _first_int(source: Any, *keys: str) -> int | None:
    if not isinstance(source, dict):
        return None
    for key in keys:
        value = _int_or_none(source.get(key))
        if value is not None:
            return value
    return None


def _int_or_none(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError, OverflowError):
        return None


def _float_or_none(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        number = float(value) if value is not None else None
    except (TypeError, ValueError, OverflowError):
        return None
    return number if number is not None and math.isfinite(number) else None
