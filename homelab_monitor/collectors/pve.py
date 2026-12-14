"""Collector for core Proxmox VE node metrics."""

from __future__ import annotations

import math
import re
import time
from datetime import UTC, datetime
from typing import Any

from homelab_monitor.providers.pve import (
    PveApiProvider,
    PveHostMetricsFileProvider,
    PveHostMetricsProvider,
)

HOST_METRICS_MAX_AGE_SECONDS = 90


class PveCollector:
    def __init__(
        self,
        provider: PveApiProvider,
        host_metrics: PveHostMetricsProvider | None = None,
        host_metrics_file: PveHostMetricsFileProvider | None = None,
    ) -> None:
        self._provider = provider
        self._host_metrics = host_metrics
        self._host_metrics_file = host_metrics_file
        self._previous_network: tuple[int | None, int | None, float, str | None] | None = None

    async def collect(self) -> dict[str, dict[str, Any]]:
        nodes = await self._provider.nodes()
        result: dict[str, dict[str, Any]] = {}
        host_temperatures: dict[str, float | None] | None = None
        network: dict[str, Any] | None = None
        local_node = None
        if self._host_metrics_file is not None:
            host_temperatures, network = await self._read_host_metrics_file()
        elif self._host_metrics is not None:
            try:
                host_temperatures = _cpu_temperatures(await self._host_metrics.sensors_json())
            except Exception:
                host_temperatures = _cpu_temperatures(None)
            try:
                counters = await self._host_metrics.network_counters("nic0")
                try:
                    boot_id = await self._host_metrics.boot_id()
                except Exception:
                    boot_id = None
                network = self._network_metrics(counters, self._now(), boot_id)
            except Exception:
                network = self._network_metrics((None, None), self._now(), None)
            try:
                local_node = self._host_metrics.local_node_name()
            except Exception:
                pass

        has_local_metrics = self._host_metrics is not None or self._host_metrics_file is not None
        target_node = _host_node_name(nodes, local_node) if has_local_metrics else None
        for node in nodes:
            name = node.get("node")
            if not isinstance(name, str) or not name:
                continue
            status = await self._provider.node_status(name)
            serialized = _serialize_node(name, node, status)
            serialized["disks"] = await self._collect_disks(name)
            if name == target_node:
                serialized["cpu_temperatures_celsius"] = host_temperatures
                serialized["network"] = network
            result[name] = serialized
        return result

    @staticmethod
    def _now() -> float:
        return time.monotonic()

    @staticmethod
    def _utc_now() -> datetime:
        return datetime.now(UTC)

    async def _read_host_metrics_file(
        self,
    ) -> tuple[dict[str, float | None], dict[str, Any]]:
        try:
            payload = await self._host_metrics_file.read()
        except Exception:
            payload = None
        sample = _parse_host_metrics_file(payload, now=self._utc_now())
        if sample is None:
            self._previous_network = None
            return _empty_cpu_temperatures(), self._network_metrics(
                (None, None), self._now(), None, valid=False
            )

        network = self._network_metrics(
            (sample["rx_bytes"], sample["tx_bytes"]),
            sample["timestamp"],
            None,
            valid=sample["fresh"],
        )
        return sample["cpu_temperatures"], network

    def _network_metrics(
        self,
        counters: tuple[int | None, int | None],
        measured_at: float,
        boot_id: str | None,
        *,
        valid: bool = True,
    ) -> dict[str, Any]:
        rx_bytes, tx_bytes = counters
        rx_rate = tx_rate = None
        previous = self._previous_network
        same_boot = valid and previous is not None and (
            boot_id is None or previous[3] is None or boot_id == previous[3]
        )
        if previous is not None and same_boot and measured_at > previous[2]:
            elapsed = measured_at - previous[2]
            if rx_bytes is not None and previous[0] is not None and rx_bytes >= previous[0]:
                rx_rate = (rx_bytes - previous[0]) / elapsed
            if tx_bytes is not None and previous[1] is not None and tx_bytes >= previous[1]:
                tx_rate = (tx_bytes - previous[1]) / elapsed
        if not valid:
            self._previous_network = None
        elif previous is None or measured_at > previous[2]:
            self._previous_network = (rx_bytes, tx_bytes, measured_at, boot_id)
        return {
            "interface": "nic0",
            "rx_bytes": rx_bytes,
            "tx_bytes": tx_bytes,
            "rx_bytes_per_second": _rounded_or_none(rx_rate),
            "tx_bytes_per_second": _rounded_or_none(tx_rate),
            "rx_mbit_per_second": _rounded_or_none(
                rx_rate * 8 / 1_000_000 if rx_rate is not None else None, 6
            ),
            "tx_mbit_per_second": _rounded_or_none(
                tx_rate * 8 / 1_000_000 if tx_rate is not None else None, 6
            ),
        }

    async def _collect_disks(self, node_name: str) -> list[dict[str, Any]]:
        disks = await self._provider.node_disks(node_name)
        result = []
        for disk in disks:
            device = disk.get("devpath")
            if not isinstance(device, str) or not device:
                continue
            temperature = None
            smart = {}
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
                    **_smart_counters(smart),
                }
            )
        return result


_SMART_TEXT_TEMPERATURE = re.compile(
    r"^\s*(?:Current\s+Drive\s+)?Temperature\s*:\s*(-?\d+(?:\.\d+)?)"
    r"(?:\s*(?:C|Celsius))?\s*$",
    re.I | re.M,
)


def _temperature_value(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, str):
        match = re.match(r"^\s*(-?\d+(?:\.\d+)?)", value)
        if not match:
            return None
        value = match.group(1)
    try:
        temperature = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(temperature) or temperature <= 0:
        return None
    return temperature


def _smart_temperature(smart: dict[str, Any]) -> float | None:
    report = smart.get("text")
    if isinstance(report, str):
        match = _SMART_TEXT_TEMPERATURE.search(report)
        if match:
            temperature = _temperature_value(match.group(1))
            if temperature is not None:
                return temperature

    attributes = smart.get("attributes")
    if isinstance(attributes, list):
        for attribute in attributes:
            if not isinstance(attribute, dict):
                continue
            attribute_id = str(attribute.get("id", "")).strip()
            name = str(attribute.get("name", "")).strip().casefold()
            if attribute_id == "194" or name == "temperature_celsius":
                temperature = _temperature_value(attribute.get("raw"))
                if temperature is not None:
                    return temperature
    return None


_SMART_COUNTER_FIELDS = {
    "crc_errors": (("199", "udma_crc_error_count"),),
    "reallocated_sectors": (
        ("5", "reallocated_sector_ct"),
        ("196", "reallocated_event_count"),
    ),
    "pending_sectors": (("197", "current_pending_sector"),),
}


def _smart_counters(smart: dict[str, Any]) -> dict[str, int | None]:
    attributes = smart.get("attributes")
    attributes = [item for item in attributes if isinstance(item, dict)] if isinstance(attributes, list) else []
    result = {}
    for field, aliases in _SMART_COUNTER_FIELDS.items():
        result[field] = None
        for attribute_id, attribute_name in aliases:
            for attribute in attributes:
                current_id = str(attribute.get("id", "")).strip()
                current_name = str(attribute.get("name", "")).strip().casefold()
                if current_id != attribute_id and current_name != attribute_name:
                    continue
                value = _smart_raw_counter(attribute.get("raw"))
                if value is not None:
                    result[field] = value
                    break
            if result[field] is not None:
                break
    return result


_RAW_COUNTER = re.compile(r"^\s*(0[xX][0-9a-fA-F]+|\d+)(?:\s*\([^)]*\))?\s*$")


def _smart_raw_counter(raw: Any) -> int | None:
    if isinstance(raw, bool) or raw is None:
        return None
    if isinstance(raw, int):
        return raw if raw >= 0 else None
    if not isinstance(raw, str):
        return None
    match = _RAW_COUNTER.fullmatch(raw)
    if not match:
        return None
    token = match.group(1)
    try:
        value = int(token, 16 if token.lower().startswith("0x") else 10)
    except ValueError:
        return None
    return value if value >= 0 else None


def _cpu_temperatures(sensors: Any) -> dict[str, float | None]:
    keys = ["package_id_0", "core_0", "core_1", "core_2", "core_3"]
    result: dict[str, float | None] = {key: None for key in keys}
    if not isinstance(sensors, dict):
        return result
    for chip_name, chip in sensors.items():
        if not isinstance(chip_name, str) or not chip_name.casefold().startswith("coretemp"):
            continue
        if not isinstance(chip, dict):
            continue
        for label, key in (
            ("Package id 0", "package_id_0"),
            ("Core 0", "core_0"),
            ("Core 1", "core_1"),
            ("Core 2", "core_2"),
            ("Core 3", "core_3"),
        ):
            if result[key] is not None:
                continue
            section = chip.get(label)
            if not isinstance(section, dict):
                continue
            for name, value in section.items():
                if isinstance(name, str) and name.endswith("_input"):
                    result[key] = _finite_number(value)
                    if result[key] is not None:
                        break
    return result


def _empty_cpu_temperatures() -> dict[str, float | None]:
    return {
        "package_id_0": None,
        "core_0": None,
        "core_1": None,
        "core_2": None,
        "core_3": None,
    }


def _parse_host_metrics_file(
    payload: Any, *, now: datetime | None = None
) -> dict[str, Any] | None:
    if not isinstance(payload, dict) or not isinstance(payload.get("timestamp"), str):
        return None
    timestamp_text = payload["timestamp"].strip()
    if timestamp_text.endswith("Z"):
        timestamp_text = f"{timestamp_text[:-1]}+00:00"
    try:
        timestamp = datetime.fromisoformat(timestamp_text)
    except ValueError:
        return None
    if timestamp.tzinfo is None:
        return None
    current_time = now or datetime.now(UTC)
    if current_time.tzinfo is None:
        current_time = current_time.replace(tzinfo=UTC)
    age = (current_time - timestamp).total_seconds()
    fresh = -5 <= age <= HOST_METRICS_MAX_AGE_SECONDS

    temperatures = payload.get("cpu_temperatures_celsius")
    temperatures = temperatures if isinstance(temperatures, dict) else {}
    cpu_temperatures = {
        "package_id_0": _finite_number(temperatures.get("package")),
        "core_0": _finite_number(temperatures.get("core_0")),
        "core_1": _finite_number(temperatures.get("core_1")),
        "core_2": _finite_number(temperatures.get("core_2")),
        "core_3": _finite_number(temperatures.get("core_3")),
    }
    network = payload.get("network")
    if not isinstance(network, dict) or network.get("interface") != "nic0":
        network = {}
    return {
        "timestamp": timestamp.timestamp(),
        "fresh": fresh,
        "cpu_temperatures": cpu_temperatures,
        "rx_bytes": _nonnegative_counter(network.get("rx_bytes")),
        "tx_bytes": _nonnegative_counter(network.get("tx_bytes")),
    }


def _nonnegative_counter(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value >= 0 else None
    if isinstance(value, str) and value.isdecimal():
        return int(value)
    return None


def _host_node_name(nodes: list[dict[str, Any]], local_node: str | None) -> str | None:
    names = [node.get("node") for node in nodes if isinstance(node.get("node"), str)]
    if len(names) == 1:
        return names[0]
    if isinstance(local_node, str):
        for name in names:
            if name.casefold() == local_node.casefold():
                return name
    return None


def _finite_number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _rounded_or_none(value: float | None, digits: int = 3) -> float | None:
    return round(value, digits) if value is not None and math.isfinite(value) else None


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
        "memory_used_percent": _memory_percent(status),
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


def _memory_percent(status: dict[str, Any]) -> float | None:
    memory = status.get("memory") if isinstance(status.get("memory"), dict) else {}
    used = _finite_number(memory.get("used") if memory else status.get("mem"))
    total = _finite_number(memory.get("total") if memory else status.get("maxmem"))
    return round(used * 100 / total, 2) if used is not None and total is not None and total > 0 else None
