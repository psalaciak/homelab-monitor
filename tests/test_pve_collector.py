import pytest

from homelab_monitor.collectors.pve import PveCollector, _smart_temperature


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
    assert nodes["pve1"]["load_average"]["one"] == 0.5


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
