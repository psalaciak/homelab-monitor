"""Collector for core Proxmox VE node metrics."""

from __future__ import annotations

from typing import Any

from homelab_monitor.providers.pve import PveApiProvider


class PveCollector:
    def __init__(self, provider: PveApiProvider) -> None:
        self._provider = provider

    async def collect(self) -> dict[str, dict[str, Any]]:
        nodes = await self._provider.nodes()
        result: dict[str, dict[str, Any]] = {}
        for node in nodes:
            name = node.get("node")
            if not isinstance(name, str) or not name:
                continue
            status = await self._provider.node_status(name)
            result[name] = _serialize_node(name, node, status)
        return result


def _serialize_node(name: str, node: dict[str, Any], status: dict[str, Any]) -> dict[str, Any]:
    cpu_fraction = _number(status.get("cpu"), 0.0)
    load_average = status.get("loadavg", [0.0, 0.0, 0.0])
    if not isinstance(load_average, list):
        load_average = [0.0, 0.0, 0.0]
    return {
        "name": name,
        "status": str(node.get("status", "unknown")),
        "cpu_percent": round(cpu_fraction * 100, 2),
        "cpu_cores": _integer(status.get("cpuinfo", {}).get("cpus") if isinstance(status.get("cpuinfo"), dict) else status.get("maxcpu")),
        "memory_used": _integer(status.get("memory", {}).get("used") if isinstance(status.get("memory"), dict) else status.get("mem")),
        "memory_total": _integer(status.get("memory", {}).get("total") if isinstance(status.get("memory"), dict) else status.get("maxmem")),
        "uptime_seconds": _integer(status.get("uptime")),
        "load_average": {
            "one": _number(load_average[0] if len(load_average) > 0 else 0.0, 0.0),
            "five": _number(load_average[1] if len(load_average) > 1 else 0.0, 0.0),
            "fifteen": _number(load_average[2] if len(load_average) > 2 else 0.0, 0.0),
        },
    }


def _integer(value: Any) -> int:
    return int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0


def _number(value: Any, default: float) -> float:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else default
