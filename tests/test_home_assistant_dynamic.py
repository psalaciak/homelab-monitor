from home_assistant.custom_components.homelab_monitor.data import normalize_snapshot
from home_assistant.custom_components.homelab_monitor.coordinator import metric_value
from home_assistant.custom_components.homelab_monitor.entity_descriptions import (
    POOL_METRICS,
    discover_pool_metrics,
)


def test_home_assistant_pool_discovery_scales_to_new_arbitrary_pool_names():
    initial = {
        "Orchid": {"name": "Orchid"},
        "cold-storage_2": {"name": "cold-storage_2"},
        "pool with spaces": {"name": "pool with spaces"},
    }
    discovered = discover_pool_metrics(initial)

    assert len(discovered) == 3 * len(POOL_METRICS)
    assert {name for name, _ in discovered} == set(initial)
    assert all(
        {metric.key for name, metric in discovered if name == pool_name}
        == {metric.key for metric in POOL_METRICS}
        for pool_name in initial
    )

    # A new API pool is picked up by the same discovery function, without a
    # pool-specific entry in code or configuration.
    updated = {**initial, "new-pool-added-later": {"name": "new-pool-added-later"}}
    updated_discovered = discover_pool_metrics(updated)
    assert len(updated_discovered) == 4 * len(POOL_METRICS)
    assert {name for name, _ in updated_discovered} == set(updated)


def test_home_assistant_pool_snapshot_keeps_scrub_associated_with_its_pool():
    pool_names = ["Orchid", "cold-storage_2", "new-pool-added-later"]
    truenas = {
        "status": "ok",
        "pools": [{"name": name, "topology": {"data": [name]}} for name in pool_names],
        "scrubs": [
            {"pool": name, "last_state": f"scrub-{name}"}
            for name in pool_names
        ],
    }

    snapshot = normalize_snapshot(truenas, available=True)

    assert set(snapshot["pools"]) == set(pool_names)
    for name in pool_names:
        assert snapshot["pools"][name]["scrub"]["last_state"] == f"scrub-{name}"
        assert snapshot["pools"][name]["topology"]["data"] == [name]


def test_capacity_used_and_free_are_converted_from_bytes_to_gib():
    metrics = {metric.key: metric for metric in POOL_METRICS}
    pool = {
        "size": 8 * 1024**3,
        "used": 3 * 1024**3,
        "free": 5 * 1024**3,
    }

    assert [metric_value(pool, metrics[key]) for key in ("size", "used", "free")] == [8, 3, 5]
    for key in ("size", "used", "free"):
        metric = metrics[key]
        assert metric.unit == "GiB"
        assert metric.device_class == "data_size"
        assert metric.state_class == "measurement"


def test_finished_scrub_progress_is_100_percent():
    metric = next(metric for metric in POOL_METRICS if metric.key == "scrub_progress")

    assert metric_value(
        {"scrub": {"last_state": "FINISHED", "progress_percent": 37, "reported_percentage": 42}},
        metric,
    ) == 100


def test_running_scrub_uses_progress_percent():
    metric = next(metric for metric in POOL_METRICS if metric.key == "scrub_progress")

    assert metric_value(
        {"scrub": {"last_state": "SCANNING", "progress_percent": 37, "reported_percentage": 42}},
        metric,
    ) == 37


def test_scrub_progress_falls_back_to_reported_percentage():
    metric = next(metric for metric in POOL_METRICS if metric.key == "scrub_progress")

    assert metric_value(
        {"scrub": {"last_state": "SCANNING", "progress_percent": None, "reported_percentage": 42}},
        metric,
    ) == 42


def test_scrub_progress_is_none_when_no_percentage_is_available():
    metric = next(metric for metric in POOL_METRICS if metric.key == "scrub_progress")

    assert metric_value(
        {"scrub": {"last_state": "SCANNING", "progress_percent": None, "reported_percentage": None}},
        metric,
    ) is None
