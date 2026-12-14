import json
from datetime import UTC, datetime, timedelta

import pytest

from homelab_monitor.collectors.pve import (
    PveCollector,
    _cpu_temperatures,
    _parse_host_metrics_file,
    _smart_counters,
    _smart_temperature,
)
from homelab_monitor.providers.pve import PveHostMetricsFileProvider


class FakePveProvider:
    async def nodes(self):
        return [{"node": "pve1", "status": "online"}]

    async def node_status(self, name: str):
        assert name == "pve1"
        return {
            "cpu": 0.125,
            "cpuinfo": {"cpus": 8},
            "memory": {"used": 4294967296, "total": 17179869184},
            "uptime": 3600,
            "loadavg": [0.5, 0.4, 0.3],
        }

    async def node_disks(self, name: str):
        assert name == "pve1"
        return []


@pytest.mark.asyncio
async def test_collects_core_node_metrics() -> None:
    nodes = await PveCollector(FakePveProvider()).collect()

    assert nodes["pve1"]["cpu_percent"] == 12.5
    assert nodes["pve1"]["memory_total"] == 17179869184
    assert nodes["pve1"]["memory_used_percent"] == 25.0
    assert nodes["pve1"]["load_average"]["one"] == 0.5


def test_memory_percentage_handles_zero_or_missing_values() -> None:
    from homelab_monitor.collectors.pve import _serialize_node

    assert _serialize_node("pve1", {}, {"memory": {"used": 0, "total": 100}})["memory_used_percent"] == 0
    assert _serialize_node("pve1", {}, {"memory": {"used": 100, "total": 0}})["memory_used_percent"] is None
    assert _serialize_node("pve1", {}, {"memory": {"total": 100}})["memory_used_percent"] is None
    assert _serialize_node("pve1", {}, {})["memory_used_percent"] is None


def test_smart_temperature_reads_primary_nvme_temperature_from_text() -> None:
    smart = {
        "type": "text",
        "text": (
            "SMART/Health Information (NVMe Log 0x02)\n"
            "Temperature: 39 Celsius\n"
            "Temperature Sensor 1: 39 Celsius\n"
            "Temperature Sensor 2: 72 Celsius"
        ),
    }

    assert _smart_temperature(smart) == 39.0


def test_smart_temperature_reads_ata_attribute_by_id() -> None:
    smart = {"type": "ata", "attributes": [{"id": "194", "name": "Temperature_Celsius", "raw": "40"}]}

    assert _smart_temperature(smart) == 40.0


def test_smart_temperature_reads_ata_attribute_by_name() -> None:
    smart = {"type": "ata", "attributes": [{"id": "190", "name": "Temperature_Celsius", "raw": "41"}]}

    assert _smart_temperature(smart) == 41.0


@pytest.mark.parametrize("smart", [{}, {"type": "text", "text": "SMART data unavailable"}, {"attributes": []}])
def test_smart_temperature_is_none_when_temperature_is_missing(smart: dict) -> None:
    assert _smart_temperature(smart) is None


@pytest.mark.parametrize("raw", ["not-a-number", "0", 0, float("nan"), float("inf")])
def test_smart_temperature_rejects_invalid_or_zero_ata_values(raw: object) -> None:
    smart = {"attributes": [{"id": "194", "raw": raw}]}

    assert _smart_temperature(smart) is None


@pytest.mark.parametrize("text", ["Temperature: 0 Celsius", "Temperature: invalid Celsius"])
def test_smart_temperature_rejects_invalid_or_zero_text_values(text: str) -> None:
    assert _smart_temperature({"type": "text", "text": text}) is None


def test_smart_temperature_does_not_use_nvme_secondary_sensor_without_primary() -> None:
    smart = {"type": "text", "text": "Temperature Sensor 2: 72 Celsius"}

    assert _smart_temperature(smart) is None


def test_smart_counters_map_hdd_ids_and_read_raw_values() -> None:
    smart = {
        "attributes": [
            {"id": 199, "name": "UDMA_CRC_Error_Count", "raw": "0"},
            {"id": 5, "name": "Reallocated_Sector_Ct", "raw": "12 (0 0 0)"},
            {"id": 197, "name": "Current_Pending_Sector", "raw": "3"},
        ]
    }

    assert _smart_counters(smart) == {
        "crc_errors": 0,
        "reallocated_sectors": 12,
        "pending_sectors": 3,
    }


def test_smart_counters_map_fanxiang_ssd_reallocated_event_count_by_name() -> None:
    smart = {
        "attributes": [
            {"id": "196", "name": "Reallocated_Event_Count", "raw": 7},
            {"id": "199", "name": "Other_Name", "raw": "0x10"},
        ]
    }

    assert _smart_counters(smart) == {
        "crc_errors": 16,
        "reallocated_sectors": 7,
        "pending_sectors": None,
    }


def test_smart_counters_recognize_attribute_names_without_known_ids() -> None:
    smart = {
        "attributes": [
            {"id": "unknown", "name": "UDMA_CRC_Error_Count", "raw": "2"},
            {"id": "unknown", "name": "Reallocated_Sector_Ct", "raw": "4"},
            {"id": "unknown", "name": "Current_Pending_Sector", "raw": "6"},
        ]
    }

    assert _smart_counters(smart) == {
        "crc_errors": 2,
        "reallocated_sectors": 4,
        "pending_sectors": 6,
    }


def test_smart_counters_reject_missing_and_ambiguous_raw_values() -> None:
    smart = {
        "attributes": [
            {"id": 199, "raw": "1 2 3"},
            {"id": 5, "raw": None},
        ]
    }

    assert _smart_counters(smart) == {
        "crc_errors": None,
        "reallocated_sectors": None,
        "pending_sectors": None,
    }


def test_cpu_temperatures_read_only_coretemp_package_and_four_cores() -> None:
    sensors = {
        "acpitz-acpi-0": {"temp1": {"temp1_input": 27.0}},
        "nvme-pci-0100": {"Composite": {"temp1_input": 72.0}},
        "coretemp-isa-0000": {
            "Package id 0": {"temp1_input": 45.0},
            "Core 0": {"temp2_input": 40.0},
            "Core 1": {"temp3_input": 41.0},
            "Core 2": {"temp4_input": 42.0},
            "Core 3": {"temp5_input": 43.0},
            "Core 4": {"temp6_input": 44.0},
        },
    }

    assert _cpu_temperatures(sensors) == {
        "package_id_0": 45.0,
        "core_0": 40.0,
        "core_1": 41.0,
        "core_2": 42.0,
        "core_3": 43.0,
    }


@pytest.mark.parametrize("sensors", [None, {}, {"nvme-isa-0000": {"Composite": {"temp1_input": 50}}}])
def test_cpu_temperatures_are_null_when_coretemp_is_unavailable(sensors) -> None:
    assert _cpu_temperatures(sensors) == {
        "package_id_0": None,
        "core_0": None,
        "core_1": None,
        "core_2": None,
        "core_3": None,
    }


class FakeHostMetricsProvider:
    def __init__(self, counters, boot_ids=None):
        self.counters = iter(counters)
        self.boot_ids = iter(boot_ids or ("boot-1",) * 10)

    async def sensors_json(self):
        return {"coretemp-isa-0000": {"Package id 0": {"temp1_input": 50.0}}}

    async def network_counters(self, interface="nic0"):
        assert interface == "nic0"
        return next(self.counters)

    async def boot_id(self):
        return next(self.boot_ids)

    def local_node_name(self):
        return "pve1"


def test_network_first_sample_has_null_speeds(monkeypatch) -> None:
    times = iter((10.0,))
    monkeypatch.setattr(PveCollector, "_now", staticmethod(lambda: next(times)))
    collector = PveCollector(FakePveProvider(), FakeHostMetricsProvider([(1000, 2000)]))

    node = run_collect(collector)["pve1"]

    assert node["network"] == {
        "interface": "nic0",
        "rx_bytes": 1000,
        "tx_bytes": 2000,
        "rx_bytes_per_second": None,
        "tx_bytes_per_second": None,
        "rx_mbit_per_second": None,
        "tx_mbit_per_second": None,
    }


def test_network_speeds_use_actual_elapsed_time(monkeypatch) -> None:
    times = iter((10.0, 12.0))
    monkeypatch.setattr(PveCollector, "_now", staticmethod(lambda: next(times)))
    collector = PveCollector(FakePveProvider(), FakeHostMetricsProvider([(1000, 2000), (2000, 4000)]))

    run_collect(collector)
    network = run_collect(collector)["pve1"]["network"]

    assert network["rx_bytes_per_second"] == 500.0
    assert network["tx_bytes_per_second"] == 1000.0
    assert network["rx_mbit_per_second"] == 0.004
    assert network["tx_mbit_per_second"] == 0.008


def test_network_counter_reset_rebaselines_without_negative_speeds(monkeypatch) -> None:
    times = iter((10.0, 12.0, 14.0))
    monkeypatch.setattr(PveCollector, "_now", staticmethod(lambda: next(times)))
    collector = PveCollector(
        FakePveProvider(), FakeHostMetricsProvider([(1000, 2000), (10, 20), (110, 220)])
    )

    run_collect(collector)
    reset_sample = run_collect(collector)["pve1"]["network"]
    after_reset = run_collect(collector)["pve1"]["network"]

    assert reset_sample["rx_bytes_per_second"] is None
    assert reset_sample["tx_bytes_per_second"] is None
    assert after_reset["rx_bytes_per_second"] == 50.0
    assert after_reset["tx_bytes_per_second"] == 100.0


def test_network_host_restart_resets_rates_even_if_counters_increased(monkeypatch) -> None:
    times = iter((10.0, 12.0))
    monkeypatch.setattr(PveCollector, "_now", staticmethod(lambda: next(times)))
    host = FakeHostMetricsProvider(
        [(1000, 2000), (1500, 2500)], boot_ids=("boot-1", "boot-2")
    )
    collector = PveCollector(FakePveProvider(), host)

    run_collect(collector)
    network = run_collect(collector)["pve1"]["network"]

    assert network["rx_bytes_per_second"] is None
    assert network["tx_bytes_per_second"] is None


def test_host_metrics_file_provider_and_collector_read_host_snapshot(tmp_path, monkeypatch) -> None:
    now = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
    path = tmp_path / "metrics.json"
    write_host_metrics(path, now, rx_bytes=1000, tx_bytes=2000)
    monkeypatch.setattr(PveCollector, "_utc_now", staticmethod(lambda: now))
    local_provider = LocalMetricsMustNotBeRead()
    collector = PveCollector(
        FakePveProvider(),
        host_metrics=local_provider,
        host_metrics_file=PveHostMetricsFileProvider(path),
    )

    node = run_collect(collector)["pve1"]

    assert node["cpu_temperatures_celsius"] == {
        "package_id_0": 50.0,
        "core_0": 38.0,
        "core_1": 40.0,
        "core_2": 40.0,
        "core_3": 47.0,
    }
    assert node["network"]["interface"] == "nic0"
    assert node["network"]["rx_bytes"] == 1000
    assert node["network"]["tx_bytes"] == 2000
    assert node["network"]["rx_bytes_per_second"] is None
    assert node["network"]["tx_mbit_per_second"] is None
    assert local_provider.calls == 0


def test_host_metrics_file_network_rates_use_sample_timestamp_delta(tmp_path, monkeypatch) -> None:
    first = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
    now_values = iter((first, first + timedelta(seconds=10)))
    path = tmp_path / "metrics.json"
    write_host_metrics(path, first, rx_bytes=1000, tx_bytes=2000)
    monkeypatch.setattr(PveCollector, "_utc_now", staticmethod(lambda: next(now_values)))
    collector = PveCollector(
        FakePveProvider(), host_metrics_file=PveHostMetricsFileProvider(path)
    )

    run_collect(collector)
    write_host_metrics(path, first + timedelta(seconds=10), rx_bytes=2000, tx_bytes=4000)
    network = run_collect(collector)["pve1"]["network"]

    assert network["rx_bytes_per_second"] == 100.0
    assert network["tx_bytes_per_second"] == 200.0
    assert network["rx_mbit_per_second"] == 0.0008
    assert network["tx_mbit_per_second"] == 0.0016


@pytest.mark.parametrize("contents", [None, "{invalid json"])
@pytest.mark.asyncio
async def test_missing_or_invalid_host_metrics_file_does_not_fail_pve_collection(
    tmp_path, contents
) -> None:
    path = tmp_path / "metrics.json"
    if contents is not None:
        path.write_text(contents, encoding="utf-8")
    collector = PveCollector(
        FakePveProvider(), host_metrics_file=PveHostMetricsFileProvider(path)
    )

    node = await collector.collect()
    pve_node = node["pve1"]

    assert pve_node["cpu_percent"] == 12.5
    assert pve_node["cpu_temperatures_celsius"] == {
        "package_id_0": None,
        "core_0": None,
        "core_1": None,
        "core_2": None,
        "core_3": None,
    }
    assert pve_node["network"]["rx_bytes_per_second"] is None
    assert pve_node["network"]["tx_bytes_per_second"] is None


def test_stale_host_metrics_file_resets_network_baseline(tmp_path, monkeypatch) -> None:
    now = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
    path = tmp_path / "metrics.json"
    write_host_metrics(path, now, rx_bytes=1000, tx_bytes=2000)
    monkeypatch.setattr(PveCollector, "_utc_now", staticmethod(lambda: now))
    collector = PveCollector(
        FakePveProvider(), host_metrics_file=PveHostMetricsFileProvider(path)
    )

    run_collect(collector)
    write_host_metrics(path, now - timedelta(seconds=120), rx_bytes=9000, tx_bytes=10000)
    stale_network = run_collect(collector)["pve1"]["network"]

    assert stale_network["rx_bytes"] == 9000
    assert stale_network["rx_bytes_per_second"] is None
    assert stale_network["tx_bytes_per_second"] is None
    assert _parse_host_metrics_file(
        json.loads(path.read_text(encoding="utf-8")), now=now
    )["fresh"] is False


def test_host_metrics_file_rejects_timestamp_without_timezone() -> None:
    payload = {
        "timestamp": "2026-12-14T12:00:00",
        "cpu_temperatures_celsius": {"package": 50},
    }

    assert _parse_host_metrics_file(
        payload, now=datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
    ) is None


def write_host_metrics(path, timestamp, *, rx_bytes, tx_bytes) -> None:
    path.write_text(
        json.dumps(
            {
                "timestamp": timestamp.isoformat(),
                "cpu_temperatures_celsius": {
                    "package": 50.0,
                    "core_0": 38.0,
                    "core_1": 40.0,
                    "core_2": 40.0,
                    "core_3": 47.0,
                },
                "network": {
                    "interface": "nic0",
                    "rx_bytes": rx_bytes,
                    "tx_bytes": tx_bytes,
                },
            }
        ),
        encoding="utf-8",
    )


class LocalMetricsMustNotBeRead:
    def __init__(self):
        self.calls = 0

    async def sensors_json(self):
        self.calls += 1
        raise AssertionError("local sensors must not be used when file input is configured")

    async def network_counters(self, interface="nic0"):
        self.calls += 1
        raise AssertionError("local sysfs must not be used when file input is configured")


def run_collect(collector):
    import asyncio

    return asyncio.run(collector.collect())
