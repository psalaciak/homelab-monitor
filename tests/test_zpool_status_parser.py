from homelab_monitor.parsers.zpool_status import parse_scrub_status


def test_parse_completed_scrub() -> None:
    scrub = parse_scrub_status(
        "  scan: scrub repaired 0B in 00:01:12 with 0 errors on Sun Jul 27 12:00:00 2026\n"
    )

    assert scrub == {
        "state": "completed",
        "summary": "scrub repaired 0B in 00:01:12 with 0 errors on Sun Jul 27 12:00:00 2026",
        "errors": 0,
        "completed_at": "2026-07-27T12:00:00",
    }


def test_parse_in_progress_scrub() -> None:
    scrub = parse_scrub_status("  scan: scrub in progress since Sun Jul 27 12:00:00 2026\n")

    assert scrub["state"] == "in_progress"
    assert scrub["errors"] is None
