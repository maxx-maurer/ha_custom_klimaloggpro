"""Config flow for the TFA KlimaLogg Pro integration."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult

from .const import CHANNELS, CONF_HUMID, CONF_TEMP, DOMAIN

STEP_USER_DATA_SCHEMA = vol.Schema(
    {
        vol.Required("name", default="Klimalogg"): str,
        **{
            vol.Optional(key.format(channel), default=channel == 0): bool
            for channel in CHANNELS
            for key in (CONF_TEMP, CONF_HUMID)
        },
    }
)


class KlimaLoggConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for the KlimaLogg Pro."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for a name and the channels to add."""
        # Only one USB transceiver can be used at a time.
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")

        errors: dict[str, str] = {}
        if user_input is not None:
            if len(user_input["name"].strip()) < 3:
                errors["name"] = "name_too_short"
            else:
                return self.async_create_entry(
                    title=user_input["name"].strip(), data=user_input
                )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                STEP_USER_DATA_SCHEMA, user_input
            ),
            errors=errors,
        )
