from home_assistant.custom_components.homelab_monitor.data import normalize_snapshot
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
