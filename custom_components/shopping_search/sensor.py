"""A diagnostic sensor: when prices were last checked, and what is still missing."""

from __future__ import annotations

from datetime import timedelta

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.start import async_at_started
from homeassistant.util import dt as dt_util

from .const import DOMAIN, SIGNAL_CHANGED
from .manager import PriceManager

# Notices a new day and items added to or removed from the lists.
SCAN_INTERVAL = timedelta(minutes=10)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the sensor."""
    async_add_entities([LastPriceCheck(hass.data[DOMAIN], entry)], update_before_add=True)


class LastPriceCheck(SensorEntity):
    """When the last prices arrived.

    It has no state class on purpose: Home Assistant then keeps it only as long
    as other state changes (10 days by default), never in long-term statistics.
    """

    _attr_has_entity_name = True
    _attr_translation_key = "last_price_check"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _unrecorded_attributes = frozenset({"waiting"})  # may be long

    def __init__(self, manager: PriceManager, entry: ConfigEntry) -> None:
        """Set up."""
        self._manager = manager
        self._attr_unique_id = f"{entry.entry_id}-last_price_check"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="Shopping Search",
            entry_type=DeviceEntryType.SERVICE,
        )

    async def async_added_to_hass(self) -> None:
        """Follow every change, and look again once all lists are loaded."""

        @callback
        def update(_: HomeAssistant | None = None) -> None:
            self.async_schedule_update_ha_state(True)

        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_CHANGED, update))
        self.async_on_remove(async_at_started(self.hass, update))

    async def async_update(self) -> None:
        """Read what the manager knows. This asks the price site nothing."""
        self._attr_available = self._manager.enabled
        status = await self._manager.async_status()
        last = status.pop("last")
        self._attr_native_value = dt_util.utc_from_timestamp(int(last)) if last else None
        if until := status["next_try"]:
            status["next_try"] = dt_util.as_local(dt_util.utc_from_timestamp(int(until)))
        self._attr_extra_state_attributes = status
