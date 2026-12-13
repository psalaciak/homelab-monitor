"""Config flow for HomeLab Monitor."""

from __future__ import annotations

import voluptuous as vol

from homeassistant import config_entries
from .const import CONF_SOURCE_ENTITY, DEFAULT_SOURCE_ENTITY, DOMAIN


class HomeLabMonitorConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Configure the HomeLab Monitor REST sensor entity."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        """Select the source entity created by the REST package."""
        if user_input is not None:
            await self.async_set_unique_id(user_input[CONF_SOURCE_ENTITY])
            self._abort_if_unique_id_configured()
            return self.async_create_entry(title="HomeLab Monitor", data=user_input)
        schema = vol.Schema(
            {vol.Required(CONF_SOURCE_ENTITY, default=DEFAULT_SOURCE_ENTITY): str}
        )
        return self.async_show_form(step_id="user", data_schema=schema)

