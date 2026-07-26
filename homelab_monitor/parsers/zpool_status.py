"""Parser for scrub information in locale-neutral `zpool status` output."""

from __future__ import annotations

import re
from datetime import datetime


_SCAN_LINE = re.compile(r"^\s*scan:\s*(?P<summary>.+)$", re.MULTILINE)
_ERRORS = re.compile(r"\bwith\s+(?P<errors>\d+)\s+errors?\b")
_COMPLETED_AT = re.compile(r"\bon\s+(?P<timestamp>[A-Z][a-z]{2}\s+[A-Z][a-z]{2}\s+\d{1,2}\s+\d{2}:\d{2}:\d{2}\s+\d{4})$")


def parse_scrub_status(output: str) -> dict[str, str | int | None]:
    """Extract scrub state from `zpool status -p <pool>` output."""
    match = _SCAN_LINE.search(output)
    if not match:
        return {"state": "unknown", "summary": None, "errors": None, "completed_at": None}

    summary = match.group("summary").strip()
    errors_match = _ERRORS.search(summary)
    completed_match = _COMPLETED_AT.search(summary)
    completed_at: str | None = None
    if completed_match:
        try:
            completed_at = datetime.strptime(completed_match.group("timestamp"), "%a %b %d %H:%M:%S %Y").isoformat()
        except ValueError:
            completed_at = None
    if summary.startswith("scrub in progress"):
        state = "in_progress"
    elif summary.startswith("scrub repaired"):
        state = "completed"
    elif summary == "none requested":
        state = "none"
    else:
        state = "unknown"
    return {
        "state": state,
        "summary": summary,
        "errors": int(errors_match.group("errors")) if errors_match else None,
        "completed_at": completed_at,
    }
