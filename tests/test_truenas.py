import asyncio
import json
import logging

import pytest

from homelab_monitor.collectors.truenas import TruenasCollector, parse_snapshot
from homelab_monitor.application import Application
from homelab_monitor.cache import Cache
from homelab_monitor.config import Settings
from homelab_monitor.providers.truenas import (
    TruenasAuthenticationError,
    TruenasError,
    TruenasProvider,
)


def sample_snapshot():
    return {
        "pools": [
            {
                "id": 1,
                "name": "Tank",
                "status_code": "ONLINE",
                "healthy": True,
                "warning": False,
                "size": 4_000,
                "allocated": 1_000,
                "free": 3_000,
                "topology": {
                    "data": [
                        {
                            "type": "RAIDZ1",
                            "children": [
                                {"name": "sda", "status": "ONLINE", "stats": {"read_errors": 1}},
                                {"name": "sdb", "status": "ONLINE", "stats": {"checksum_errors": 2}},
                            ],
                        }
                    ]
                },
                "scan": {
                    "state": "FINISHED",
                    "percentage": 75.0,
                    "end_time": "2026-01-02T03:04:05",
                    "errors": 0,
                },
            },
            {
                "id": 2,
                "name": "Backup",
                "status_code": "DEGRADED",
                "healthy": False,
                "warning": True,
                "size": None,
                "allocated": None,
                "free": None,
                "topology": None,
                "scan": None,
            },
            {"id": 3, "name": "boot-pool", "size": 10, "allocated": 1, "free": 9},
        ],
        "disks": [
            {
                "name": "sda",
                "model": "QEMU_HARDDISK",
                "size": 1_000,
                "serial": "virtual-serial-do-not-expose",
                "status": "HEALTHY",
                "smart_status": "PASSED",
                "read_errors": 1,
            },
            {"name": "sdb", "model": "Virtual disk", "size": None, "serial": None},
        ],
        "scrubs": [
            {"pool": 1, "pool_name": "Tank", "enabled": True, "schedule": {"month": "1"}},
        ],
        "alerts": [
            {"id": "i1", "level": "INFO", "klass": "UpdateAvailable", "text": "Update available", "dismissed": False},
            {"id": "c1", "level": "CRITICAL", "klass": "PoolHealth", "text": "Pool issue", "datetime": "now", "dismissed": False},
            {"id": "old", "level": "CRITICAL", "dismissed": True},
        ],
    }


def test_parses_pool_capacity_topology_errors_and_ignored_boot_pool():
    parsed = parse_snapshot(sample_snapshot(), frozenset({"boot-pool"}))

    tank = next(pool for pool in parsed["pools"] if pool["name"] == "Tank")
    assert tank["size"] == 4_000
    assert tank["used"] == 1_000
    assert tank["free"] == 3_000
    assert tank["used_percent"] == 25.0
    assert tank["status"] == "ONLINE"
    assert tank["errors"] == {"read": 1, "write": None, "checksum": 2}
    assert tank["topology"]["data"][0]["type"] == "RAIDZ1"
    assert {pool["name"] for pool in parsed["pools"]} == {"Tank", "Backup"}


def test_new_third_pool_is_discovered_with_the_same_schema_without_code_changes():
    raw = sample_snapshot()
    raw["pools"].append(
        {
            "id": 4,
            "name": "Archive-2026",
            "status": "ONLINE",
            "healthy": True,
            "warning": False,
            "size": 8_000,
            "allocated": 2_000,
            "free": 6_000,
            "topology": {"data": [{"type": "MIRROR", "children": [{"name": "sdc", "status": "ONLINE", "stats": {"write_errors": 3}}]}]},
            "scan": {"state": "SCANNING", "percentage": 32, "start_time": "2026-03-01T00:00:00"},
        }
    )
    raw["scrubs"].append(
        {"pool": 4, "pool_name": "Archive-2026", "enabled": False, "schedule": {"month": "2"}}
    )
    raw["disks"].append({"name": "sdc", "pool": "Archive-2026", "model": "QEMU_HARDDISK"})

    parsed = parse_snapshot(raw, frozenset({"boot-pool"}))
    pools = {pool["name"]: pool for pool in parsed["pools"]}

    assert set(pools) == {"Tank", "Backup", "Archive-2026"}
    assert len({frozenset(pool) for pool in pools.values()}) == 1
    assert pools["Archive-2026"]["errors"]["write"] == 3
    assert pools["Archive-2026"]["topology"]["data"][0]["type"] == "MIRROR"
    assert next(scrub for scrub in parsed["scrubs"] if scrub["pool"] == "Archive-2026")["enabled"] is False
    assert next(disk for disk in parsed["disks"] if disk["name"] == "sdc")["pool"] == "Archive-2026"


def test_parses_disks_and_does_not_expose_virtual_qemu_serial():
    parsed = parse_snapshot(sample_snapshot())
    disk = next(disk for disk in parsed["disks"] if disk["name"] == "sda")

    assert disk["model"] == "QEMU_HARDDISK"
    assert disk["serial"] is None
    assert disk["is_virtual"] is True
    assert disk["pool"] == "Tank"
    assert disk["smart"] == {"smart_status": "PASSED"}
    assert disk["errors"]["read"] == 1
    sdb = next(disk for disk in parsed["disks"] if disk["name"] == "sdb")
    assert sdb["pool"] == "Tank"
    assert sdb["errors"]["checksum"] == 2


def test_parses_scrub_and_does_not_invent_finished_progress():
    parsed = parse_snapshot(sample_snapshot())
    scrub = next(scrub for scrub in parsed["scrubs"] if scrub["pool"] == "Tank")

    assert scrub["enabled"] is True
    assert scrub["schedule"] == {"month": "1"}
    assert scrub["last_state"] == "FINISHED"
    assert scrub["last_scrub_at"] == "2026-01-02T03:04:05"
    assert scrub["progress_percent"] is None
    assert scrub["reported_percentage"] == 75.0
    assert scrub["errors"] == 0
    backup = next(scrub for scrub in parsed["scrubs"] if scrub["pool"] == "Backup")
    assert backup["last_state"] is None


def test_parses_active_alerts_and_preserves_information_level():
    parsed = parse_snapshot(sample_snapshot())

    assert [alert["id"] for alert in parsed["alerts"]] == ["i1", "c1"]
    assert parsed["alerts"][0]["level"] == "INFO"
    assert parsed["alerts"][0]["active"] is True


def test_null_values_remain_null():
    parsed = parse_snapshot(sample_snapshot())
    backup = next(pool for pool in parsed["pools"] if pool["name"] == "Backup")
    sdb = next(disk for disk in parsed["disks"] if disk["name"] == "sdb")

    assert backup["size"] is None
    assert backup["used_percent"] is None
    assert sdb["size"] is None
    assert sdb["serial"] is None


class FakeWebSocket:
    def __init__(self, *, auth_result=True, mismatched_id=False):
        self.sent = []
        self.closed = False
        self.auth_result = auth_result
        self.mismatched_id = mismatched_id
        self.snapshot = sample_snapshot()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        self.closed = True

    async def send(self, payload):
        request = json.loads(payload)
        self.sent.append(request)
        if self.mismatched_id:
            self.mismatched_id = False
            self._next = json.dumps({"jsonrpc": "2.0", "id": request["id"] + 100, "result": "ignored"})
            self._expected = request
        else:
            self._expected = request

    async def recv(self):
        if getattr(self, "_next", None) is not None:
            value, self._next = self._next, None
            return value
        request = self._expected
        method = request["method"]
        if method == "auth.login_with_api_key":
            result = self.auth_result
        else:
            keys = {"pool.query": "pools", "disk.query": "disks", "pool.scrub.query": "scrubs", "alert.list": "alerts"}
            result = self.snapshot[keys[method]]
        return json.dumps({"jsonrpc": "2.0", "id": request["id"], "result": result})


@pytest.mark.asyncio
async def test_provider_authenticates_once_correlates_ids_and_closes_socket(monkeypatch):
    websocket = FakeWebSocket(mismatched_id=True)
    monkeypatch.setattr("homelab_monitor.providers.truenas.websockets.connect", lambda *a, **k: websocket)

    result = await TruenasProvider("wss://nas.example/api/current", "secret-test-key").snapshot()

    assert len(result["pools"]) == 3
    assert websocket.sent[0]["method"] == "auth.login_with_api_key"
    assert websocket.sent[0]["params"] == ["secret-test-key"]
    assert websocket.closed is True
    assert len(websocket.sent) == 5


@pytest.mark.asyncio
async def test_provider_rejects_bad_api_key_and_still_closes_socket(monkeypatch):
    websocket = FakeWebSocket(auth_result=False)
    monkeypatch.setattr("homelab_monitor.providers.truenas.websockets.connect", lambda *a, **k: websocket)

    with pytest.raises(TruenasAuthenticationError, match="rejected"):
        await TruenasProvider("wss://nas.example/api/current", "bad-key").snapshot()
    assert websocket.closed is True


@pytest.mark.asyncio
async def test_provider_timeout_is_controlled(monkeypatch):
    class HangingWebSocket(FakeWebSocket):
        async def recv(self):
            await asyncio.sleep(1)

    websocket = HangingWebSocket()
    monkeypatch.setattr("homelab_monitor.providers.truenas.websockets.connect", lambda *a, **k: websocket)

    with pytest.raises(TruenasError, match="timed out"):
        await TruenasProvider("wss://nas.example/api/current", "key", timeout_seconds=0.01).snapshot()
    assert websocket.closed is True


@pytest.mark.asyncio
async def test_provider_connection_failure_is_controlled(monkeypatch):
    def fail_connect(*args, **kwargs):
        raise OSError("offline")

    monkeypatch.setattr("homelab_monitor.providers.truenas.websockets.connect", fail_connect)

    with pytest.raises(TruenasError, match="connection failed"):
        await TruenasProvider("wss://nas.example/api/current", "key").snapshot()


@pytest.mark.asyncio
async def test_provider_reports_rpc_errors(monkeypatch):
    class ApiErrorWebSocket(FakeWebSocket):
        async def recv(self):
            request = self._expected
            if request["method"] == "auth.login_with_api_key":
                return json.dumps({"jsonrpc": "2.0", "id": request["id"], "result": True})
            return json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": request["id"],
                    "error": {"code": -1, "message": "permission denied; key=secret-key"},
                }
            )

    websocket = ApiErrorWebSocket()
    monkeypatch.setattr("homelab_monitor.providers.truenas.websockets.connect", lambda *a, **k: websocket)

    with pytest.raises(TruenasError, match="permission denied") as error:
        await TruenasProvider("wss://nas.example/api/current", "secret-key").snapshot()
    assert "secret-key" not in str(error.value)
    assert websocket.closed is True


@pytest.mark.asyncio
async def test_collector_uses_provider_snapshot_once():
    class FakeProvider:
        calls = 0

        async def snapshot(self):
            self.calls += 1
            return sample_snapshot()

    provider = FakeProvider()
    data = await TruenasCollector(provider, ("boot-pool",)).collect()

    assert provider.calls == 1
    assert {pool["name"] for pool in data["pools"]} == {"Tank", "Backup"}


@pytest.mark.asyncio
async def test_truenas_failure_does_not_block_other_collectors():
    class WorkingCollector:
        async def collect(self):
            await asyncio.sleep(0)
            return {"kept": True}

    class FailedTruenasCollector:
        async def collect(self):
            raise TruenasError("temporarily offline")

    cache = Cache()

    class WorkingPveCollector(WorkingCollector):
        async def collect(self):
            return {"pve1": {"status": "online"}}

    application = Application(
        Settings(),
        cache,
        logging.getLogger("test-truenas"),
        zfs_collector=WorkingCollector(),
        pve_collector=WorkingPveCollector(),
        truenas_collector=FailedTruenasCollector(),
    )

    await application.refresh()
    snapshot, _ = await cache.snapshot()

    assert snapshot["zfs"] == {"kept": True}
    assert snapshot["pve"] == {"pve1": {"status": "online"}}
    assert snapshot["collectors"]["truenas"]["status"] == "error"
    assert snapshot["truenas"]["error"] == "temporarily offline"


@pytest.mark.asyncio
async def test_successful_truenas_snapshot_is_cached_with_update_time():
    class WorkingCollector:
        async def collect(self):
            return {"pools": [{"name": "Tank"}], "disks": [], "scrubs": [], "alerts": []}

    cache = Cache()
    application = Application(
        Settings(), cache, logging.getLogger("test-truenas"), truenas_collector=WorkingCollector()
    )

    await application.refresh()
    snapshot, _ = await cache.snapshot()

    assert snapshot["collectors"]["truenas"]["status"] == "ok"
    assert snapshot["truenas"]["pools"] == [{"name": "Tank"}]
    assert snapshot["truenas"]["last_updated"] is not None
