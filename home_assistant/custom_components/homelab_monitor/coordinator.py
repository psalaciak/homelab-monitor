"""Coordinator entity shared data helpers."""

from __future__ import annotations


def nested_value(value: dict, path: tuple[str, ...]):
    """Read a nested mapping value safely."""
    for key in path:
        if not isinstance(value, dict):
            return None
        value = value.get(key)
    return value


def metric_value(pool: dict, metric):
    """Return a sensor value converted to the units exposed by Home Assistant."""
    if metric.key == "scrub_progress":
        scrub = pool.get("scrub", {})
        if scrub.get("last_state") == "FINISHED":
            return 100
        progress = scrub.get("progress_percent")
        return progress if progress is not None else scrub.get("reported_percentage")

    value = nested_value(pool, metric.value_path)
    if metric.key in {"size", "used", "free"} and value is not None:
        return value / (1024**3)
    return value
