"""Dynamically discovered TrueNAS pool sensors."""

from __future__ import annotations

from homeassistant.components.sensor import SensorEntity
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import nested_value
from .entity_descriptions import discover_pool_metrics


async def async_setup_entry(hass, entry, async_add_entities):
    """Create entities for every pool and add entities when new pools appear."""
    coordinator = hass.data[DOMAIN][entry.entry_id]
    known = set()

    def add_new_pools():
        descriptions = discover_pool_metrics(coordinator.data.get("pools", {}))
        new_entities = []
        for pool_name, metric in descriptions:
            identity = (pool_name, metric.key)
            if identity in known:
                continue
            known.add(identity)
            new_entities.append(PoolSensor(coordinator, entry.entry_id, pool_name, metric))
        if new_entities:
            async_add_entities(new_entities)

    add_new_pools()
    coordinator.async_add_listener(add_new_pools)


class PoolSensor(CoordinatorEntity, SensorEntity):
    """A sensor representing one metric for one dynamically discovered pool."""

    _attr_has_entity_name = True

    def __init__(self, coordinator, entry_id, pool_name, metric):
        super().__init__(coordinator)
        self._pool_name = pool_name
        self._metric = metric
        self._attr_name = metric.name
        self._attr_unique_id = f"{entry_id}:{pool_name}:{metric.key}"
        self._attr_native_unit_of_measurement = metric.unit
        self._attr_device_class = metric.device_class
        self._attr_state_class = metric.state_class
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry_id}:{pool_name}")},
            name=f"TrueNAS {pool_name}",
            manufacturer="TrueNAS",
            model="Storage pool",
        )

    @property
    def available(self):
        pools = self.coordinator.data.get("pools", {})
        return self.coordinator.data.get("available", False) and self._pool_name in pools

    @property
    def native_value(self):
        pool = self.coordinator.data.get("pools", {}).get(self._pool_name)
        return nested_value(pool, self._metric.value_path) if pool else None

    @property
    def extra_state_attributes(self):
        pool = self.coordinator.data.get("pools", {}).get(self._pool_name, {})
        scrub = pool.get("scrub", {})
        return {
            "pool": self._pool_name,
            "topology": pool.get("topology"),
            "warning": pool.get("warning"),
            "healthy": pool.get("healthy"),
            "scrub_enabled": scrub.get("enabled"),
            "scrub_schedule": scrub.get("schedule"),
            "last_scrub_at": scrub.get("last_scrub_at"),
        }
