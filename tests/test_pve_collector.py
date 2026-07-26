import pytest

from homelab_monitor.collectors.pve import PveCollector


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


@pytest.mark.asyncio
async def test_collects_core_node_metrics() -> None:
    nodes = await PveCollector(FakePveProvider()).collect()

    assert nodes["pve1"]["cpu_percent"] == 12.5
    assert nodes["pve1"]["memory_total"] == 17179869184
    assert nodes["pve1"]["load_average"]["one"] == 0.5
