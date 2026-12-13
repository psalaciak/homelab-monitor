"""Collector for core Proxmox VE node metrics."""

from __future__ import annotations

import re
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
            serialized = _serialize_node(name, node, status)
            serialized["disks"] = await self._collect_disks(name)
            result[name] = serialized
        return result

    async def _collect_disks(self, node_name: str) -> list[dict[str, Any]]:
        disks = await self._provider.node_disks(node_name)
        result = []
        for disk in disks:
            device = disk.get("devpath")
            if not isinstance(device, str) or not device:
                continue
            temperature = None
            try:
                smart = await self._provider.disk_smart(node_name, device)
                temperature = _smart_temperature(smart)
            except Exception:
                # A drive without readable SMART data should not hide node metrics
                # or temperatures from other drives.
                pass
            result.append(
                {
                    "device": device,
                    "model": disk.get("model"),
                    "type": disk.get("type"),
                    "temperature_celsius": temperature,
                }
            )
        return result


_SMART_TEMPERATURE_PATTERNS = (
    re.compile(r"(?:Current\s+Drive\s+)?Temperature\s*:\s*(-?\d+(?:\.\d+)?)\s*(?:C|Celsius)\b", re.I),
    re.compile(
        r"(?:194|190)\s+(?:Temperature_Celsius|Airflow_Temperature_Cel|Drive_Temperature)"
        r"(?:\s+\S+){7}\s+(-?\d+)\b",
        re.I,
    ),
)


def _smart_temperature(smart: dict[str, Any]) -> float | None:
    # Proxmox returns smartctl output as text for supported device types.
    report = smart.get("text")
    if not isinstance(report, str):
        return None
    for pattern in _SMART_TEMPERATURE_PATTERNS:
        match = pattern.search(report)
        if match:
            return _number(match.group(1), 0.0)
    return None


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
