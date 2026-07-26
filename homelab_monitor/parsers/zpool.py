"""Parser for the deliberately narrow `zpool list` output used by the collector."""

from __future__ import annotations

from dataclasses import dataclass


class ZpoolParseError(ValueError):
    """Raised when zpool output cannot be interpreted safely."""


@dataclass(frozen=True)
class ZpoolRecord:
    name: str
    size: int
    used: int
    free: int
    capacity: int
    health: str


def parse_zpool_list(output: str) -> list[ZpoolRecord]:
    """Parse `zpool list -H -p -o name,size,alloc,free,cap,health` output.

    We request named columns in the collector so this parser is independent of
    ZFS versions that add or reorder the default `zpool list` columns.
    """
    pools: list[ZpoolRecord] = []
    seen_names: set[str] = set()
    for line_number, line in enumerate(output.splitlines(), start=1):
        if not line.strip():
            continue
        columns = line.split("\t")
        if len(columns) != 6:
            columns = line.split()
        if len(columns) != 6:
            raise ZpoolParseError(f"Line {line_number}: expected 6 columns, got {len(columns)}.")

        name, size, used, free, capacity, health = columns
        if not name or name in seen_names:
            raise ZpoolParseError(f"Line {line_number}: pool name is missing or duplicated.")
        pools.append(
            ZpoolRecord(
                name=name,
                size=_non_negative_integer(size, "size", line_number),
                used=_non_negative_integer(used, "used", line_number),
                free=_non_negative_integer(free, "free", line_number),
                capacity=_capacity(capacity, line_number),
                health=health.upper(),
            )
        )
        seen_names.add(name)
    return pools


def _non_negative_integer(value: str, name: str, line_number: int) -> int:
    try:
        parsed = int(value)
    except ValueError as exc:
        raise ZpoolParseError(f"Line {line_number}: {name} must be an integer.") from exc
    if parsed < 0:
        raise ZpoolParseError(f"Line {line_number}: {name} cannot be negative.")
    return parsed


def _capacity(value: str, line_number: int) -> int:
    if not value.endswith("%"):
        raise ZpoolParseError(f"Line {line_number}: capacity must end with '%'.")
    capacity = _non_negative_integer(value[:-1], "capacity", line_number)
    if capacity > 100:
        raise ZpoolParseError(f"Line {line_number}: capacity cannot exceed 100%.")
    return capacity

