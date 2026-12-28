"""Shopping Search: the built-in to-do list card with search and prices."""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url, remove_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store
from homeassistant.helpers.typing import ConfigType

from .const import CARD_FILE, CARD_URL, DOMAIN, SIGNAL_CHANGED
from .manager import STORAGE_VERSION, PriceManager
from .websocket import async_register

PLATFORMS = [Platform.SENSOR]
CARD_ADDRESS = f"{DOMAIN}_card_address"

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serve the card's file and register the commands it uses."""
    card = Path(__file__).parent / "frontend" / CARD_FILE
    await hass.http.async_register_static_paths([StaticPathConfig(CARD_URL, str(card), True)])
    # Browsers keep the file for weeks; a changed file gets a new address.
    content = await hass.async_add_executor_job(card.read_bytes)
    hass.data[CARD_ADDRESS] = f"{CARD_URL}?v={sha256(content).hexdigest()[:12]}"
    async_register(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Load the links and add the card to every dashboard."""
    manager = PriceManager(hass, entry)
    await manager.async_load()
    hass.data[DOMAIN] = manager
    add_extra_js_url(hass, hass.data[CARD_ADDRESS])
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_options_changed))
    async_dispatcher_send(hass, SIGNAL_CHANGED)
    return True


async def _async_options_changed(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Show or hide the prices on open cards."""
    async_dispatcher_send(hass, SIGNAL_CHANGED)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Stop, keeping the links."""
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    manager: PriceManager = hass.data.pop(DOMAIN)
    await manager.async_save_now()
    remove_extra_js_url(hass, hass.data[CARD_ADDRESS])
    async_dispatcher_send(hass, SIGNAL_CHANGED)
    return True


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Delete the links."""
    await Store(hass, STORAGE_VERSION, DOMAIN).async_remove()
