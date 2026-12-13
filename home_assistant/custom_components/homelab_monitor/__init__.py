"""Home Assistant integration for HomeLab Monitor."""

from __future__ import annotations

from datetime import timedelta
import logging

from .const import CONF_SOURCE_ENTITY, DEFAULT_SOURCE_ENTITY, DOMAIN
from .data import normalize_snapshot

PLATFORMS = ["sensor"]
SCAN_INTERVAL = timedelta(seconds=30)
_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass, entry) -> bool:
    """Set up the integration using the existing REST sensor as its source."""
    from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

    source_entity = entry.data.get(CONF_SOURCE_ENTITY, DEFAULT_SOURCE_ENTITY)
    coordinator = DataUpdateCoordinator(
        hass,
        _LOGGER,
        name=DOMAIN,
        update_interval=SCAN_INTERVAL,
        update_method=lambda: async_get_snapshot(hass, source_entity),
    )
    await coordinator.async_config_entry_first_refresh()
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass, entry) -> bool:
    """Unload an integration entry."""
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    hass.data[DOMAIN].pop(entry.entry_id, None)
    return True


async def async_get_snapshot(hass, source_entity: str) -> dict:
    """Read the most recent response stored by Home Assistant's REST sensor."""
    state = hass.states.get(source_entity)
    if state is None:
        return {"available": False, "pools": {}}
    attributes = state.attributes
    truenas = attributes.get("truenas")
    if not isinstance(truenas, dict):
        return {"available": False, "pools": {}}
    collectors = attributes.get("collectors")
    collector_state = collectors.get("truenas", {}) if isinstance(collectors, dict) else {}
    collector_status = collector_state.get("status", truenas.get("status"))
    available = collector_status == "ok" and isinstance(truenas.get("pools"), list)
    return normalize_snapshot(truenas, available=available)
