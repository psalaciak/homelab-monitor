"""Pure helpers describing dynamically discovered pool sensors."""

from dataclasses import dataclass


@dataclass(frozen=True)
class PoolMetric:
    """A sensor metric exposed for each discovered pool."""

    key: str
    name: str
    value_path: tuple[str, ...]
    unit: str | None = None
    device_class: str | None = None
    state_class: str | None = None


POOL_METRICS = (
    PoolMetric("status", "Status", ("status",)),
    PoolMetric("health", "Health", ("health",)),
    PoolMetric("size", "Capacity", ("size",), "GiB", "data_size", "measurement"),
    PoolMetric("used", "Used", ("used",), "GiB", "data_size", "measurement"),
    PoolMetric("free", "Free", ("free",), "GiB", "data_size", "measurement"),
    PoolMetric("used_percent", "Used", ("used_percent",), "%", None, "measurement"),
    PoolMetric("read_errors", "Read errors", ("errors", "read"), None, None, "measurement"),
    PoolMetric("write_errors", "Write errors", ("errors", "write"), None, None, "measurement"),
    PoolMetric("checksum_errors", "Checksum errors", ("errors", "checksum"), None, None, "measurement"),
    PoolMetric("scrub_state", "Scrub state", ("scrub", "last_state")),
    PoolMetric("scrub_progress", "Scrub progress", ("scrub", "progress_percent"), "%", None, "measurement"),
    PoolMetric("scrub_errors", "Scrub errors", ("scrub", "errors"), None, None, "measurement"),
)


def discover_pool_metrics(pools: dict[str, dict]) -> list[tuple[str, PoolMetric]]:
    """Return the same metric set for every pool, whatever its name or count."""
    return [(pool_name, metric) for pool_name in pools for metric in POOL_METRICS]
