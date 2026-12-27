"""Setup and settings, both from the user interface."""

from __future__ import annotations

from typing import Any

import probatio

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
)

from .const import CONF_EVERY_DAYS, CONF_PRICES, DEFAULT_EVERY_DAYS, DEFAULT_PRICES, DOMAIN

SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_PRICES, default=DEFAULT_PRICES): BooleanSelector(),
        probatio.Required(CONF_EVERY_DAYS, default=DEFAULT_EVERY_DAYS): NumberSelector(
            NumberSelectorConfig(min=1, max=3, step=1, mode=NumberSelectorMode.BOX)
        ),
    }
)


class ShoppingSearchConfigFlow(ConfigFlow, domain=DOMAIN):
    """Ask once whether prices are wanted."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Set up."""
        if user_input is not None:
            return self.async_create_entry(title="Shopping Search", data={}, options=user_input)
        return self.async_show_form(step_id="user", data_schema=SCHEMA)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the settings."""
        return ShoppingSearchOptionsFlow()


class ShoppingSearchOptionsFlow(OptionsFlow):
    """Change the same settings later."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Show the settings."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(SCHEMA, self.config_entry.options),
        )
