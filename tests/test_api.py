import pytest
from fastapi.testclient import TestClient

from homelab_monitor.config import Settings
from homelab_monitor.main import create_app
from homelab_monitor.application import Application


class FakeZfsCollector:
    async def collect(self):
        return {
            "Tank": {
                "name": "Tank", "size": 2000, "used": 200, "free": 1800,
                "capacity": 10, "health": "ONLINE",
                "scrub": {"state": "completed", "summary": "scrub repaired 0B with 0 errors", "errors": 0, "completed_at": "2026-07-27T12:00:00"},
            }
        }


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    original_init = Application.__init__

    def init_with_fake_collector(self, settings, cache, logger, zfs_collector=None, pve_collector=None):
        original_init(self, settings, cache, logger, FakeZfsCollector(), pve_collector)

    monkeypatch.setattr(Application, "__init__", init_with_fake_collector)
    with TestClient(create_app(Settings())) as test_client:
        yield test_client


def test_health(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": "1.0.0"}


def test_status_returns_aggregate_payload(client: TestClient) -> None:
    response = client.get("/api/v1/status")

    assert response.status_code == 200
    assert response.json()["collectors"] == {
        "zfs": {"status": "ok"},
        "pve": {"status": "disabled"},
        "truenas": {"status": "disabled"},
    }
    assert response.json()["zfs"]["Tank"]["health"] == "ONLINE"
    assert response.json()["truenas"]["status"] == "disabled"
    assert response.json()["generated_at"] is not None


def test_pools(client: TestClient) -> None:
    assert client.get("/api/v1/pools").json() == ["Tank"]
    assert client.get("/api/v1/pool/Tank").json()["capacity"] == 10
    assert client.get("/api/v1/pool/missing").status_code == 404


def test_pve_is_empty_until_enabled(client: TestClient) -> None:
    assert client.get("/api/v1/pve").json() == {"nodes": {}}


def test_truenas_endpoint_is_controlled_when_disabled(client: TestClient) -> None:
    response = client.get("/api/v1/truenas")

    assert response.status_code == 200
    assert response.json() == {
        "status": "disabled",
        "pools": [],
        "disks": [],
        "scrubs": [],
        "alerts": [],
        "last_updated": None,
        "error": None,
    }


def test_readiness(client: TestClient) -> None:
    response = client.get("/ready")

    assert response.status_code == 200
    assert response.json()["status"] == "ready"
