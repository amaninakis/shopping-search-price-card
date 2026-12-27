"""The commands the card uses."""

from __future__ import annotations

from typing import Any

import probatio

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .const import DOMAIN, SIGNAL_CHANGED
from .manager import PriceError, PriceManager
from .prices import valid_id

NAME = probatio.All(str, probatio.Length(min=1, max=255))


def _todo_list(value: Any) -> str:
    if not isinstance(value, str) or not value.startswith("todo."):
        raise probatio.Invalid("not a to-do list")
    return value


OFF = {"enabled": False, "pause": None, "links": {}}


def _product_id(value: Any) -> str:
    if not valid_id(value):
        raise probatio.Invalid("not a product id")
    return value


@callback
def async_register(hass: HomeAssistant) -> None:
    """Register the commands."""
    for command in (ws_subscribe, ws_search, ws_link, ws_unlink, ws_rename, ws_refresh):
        websocket_api.async_register_command(hass, command)


@callback
def _manager(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> PriceManager | None:
    manager: PriceManager | None = hass.data.get(DOMAIN)
    if manager and manager.enabled:
        return manager
    connection.send_error(msg["id"], "off", "Prices are turned off")
    return None


@websocket_api.websocket_command({probatio.Required("type"): f"{DOMAIN}/subscribe"})
@callback
def ws_subscribe(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Send the links and prices now and after every change."""

    @callback
    def send() -> None:
        manager: PriceManager | None = hass.data.get(DOMAIN)
        connection.send_event(msg["id"], manager.state() if manager else OFF)

    connection.subscriptions[msg["id"]] = async_dispatcher_connect(hass, SIGNAL_CHANGED, send)
    connection.send_result(msg["id"])
    send()


@websocket_api.websocket_command(
    {probatio.Required("type"): f"{DOMAIN}/search", probatio.Required("query"): NAME}
)
@websocket_api.async_response
async def ws_search(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Search products."""
    if manager := _manager(hass, connection, msg):
        try:
            connection.send_result(msg["id"], await manager.async_search(msg["query"]))
        except PriceError as err:
            connection.send_error(msg["id"], err.why, "The price site can't be asked now")


@websocket_api.websocket_command(
    {
        probatio.Required("type"): f"{DOMAIN}/link",
        probatio.Required("name"): NAME,
        probatio.Required("product_id"): _product_id,
        probatio.Optional("title", default=""): probatio.All(str, probatio.Length(max=200)),
    }
)
@callback
def ws_link(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Link an item to a product."""
    if manager := _manager(hass, connection, msg):
        manager.async_link(msg["name"], msg["product_id"], msg["title"])
        connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {probatio.Required("type"): f"{DOMAIN}/unlink", probatio.Required("name"): NAME}
)
@callback
def ws_unlink(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Remove a link."""
    if manager := _manager(hass, connection, msg):
        manager.async_unlink(msg["name"])
        connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {
        probatio.Required("type"): f"{DOMAIN}/rename",
        probatio.Required("old"): NAME,
        probatio.Required("new"): NAME,
    }
)
@callback
def ws_rename(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Let a link follow a renamed item."""
    if manager := _manager(hass, connection, msg):
        manager.async_rename(msg["old"], msg["new"])
        connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {
        probatio.Required("type"): f"{DOMAIN}/refresh",
        probatio.Required("entity_id"): _todo_list,
    }
)
@websocket_api.async_response
async def ws_refresh(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Get what is missing today for a list on an open card."""
    if manager := _manager(hass, connection, msg):
        await manager.async_opened(msg["entity_id"])
        connection.send_result(msg["id"])
