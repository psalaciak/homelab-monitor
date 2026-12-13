"""Coordinator entity shared data helpers."""

from __future__ import annotations


def nested_value(value: dict, path: tuple[str, ...]):
    """Read a nested mapping value safely."""
    for key in path:
        if not isinstance(value, dict):
            return None
        value = value.get(key)
    return value
