"""Pure helpers for interpreting the HomeLab Monitor response."""


def normalize_snapshot(truenas: dict, *, available: bool) -> dict:
    """Index pools and scrubs without assuming pool names or a fixed count."""
    scrubs = {
        scrub.get("pool"): scrub
        for scrub in truenas.get("scrubs", [])
        if isinstance(scrub, dict) and isinstance(scrub.get("pool"), str)
    }
    pools = {}
    for pool in truenas.get("pools", []):
        if not isinstance(pool, dict) or not isinstance(pool.get("name"), str):
            continue
        name = pool["name"]
        pools[name] = {**pool, "scrub": scrubs.get(name, {})}
    return {"available": available, "pools": pools}
