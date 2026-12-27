"""Keeps the price links and asks the price site, as rarely as possible."""

from __future__ import annotations

import asyncio
from datetime import timedelta
import logging
import time
from typing import Any

import aiohttp

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    API_URL,
    CONF_EVERY_DAYS,
    CONF_PRICES,
    DEFAULT_EVERY_DAYS,
    DEFAULT_PRICES,
    DOMAIN,
    SIGNAL_CHANGED,
)
from .prices import best_matches, digest, fold, title

_LOGGER = logging.getLogger(__name__)

STORAGE_VERSION = 1
SAVE_DELAY = 2
HOUR = 3600
REFRESH_HOUR = 8  # the site's prices change overnight
SPACING = 5.0  # seconds between two requests
SEARCH_MEMORY = HOUR  # seconds a search result is reused
TIMEOUT = aiohttp.ClientTimeout(total=20)
REFUSED = (401, 403, 429, 451)


class PriceError(Exception):
    """The price site can't be asked now: "closed" (it refused) or "down"."""

    def __init__(self, why: str) -> None:
        """Remember the reason."""
        super().__init__(why)
        self.why = why


class PriceManager:
    """The links, their last known prices, and every request to the site."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Set up without loading."""
        self.hass = hass
        self.entry = entry
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, DOMAIN)
        self._links: dict[str, dict[str, Any]] = {}
        self._pause: dict[str, Any] | None = None
        self._lock = asyncio.Lock()
        self._next_request = 0.0
        self._searches: dict[str, tuple[float, list[dict[str, Any]]]] = {}
        self._found: dict[str, dict[str, Any]] = {}
        self._wanted: set[str] = set()
        self._task: asyncio.Task[None] | None = None

    async def async_load(self) -> None:
        """Load the links."""
        if data := await self._store.async_load():
            self._links = data.get("links", {})
            self._pause = data.get("pause")

    async def async_save_now(self) -> None:
        """Write pending changes before unloading."""
        await self._store.async_save(self._data())

    @callback
    def _data(self) -> dict[str, Any]:
        return {"links": self._links, "pause": self._pause}

    @callback
    def _changed(self) -> None:
        self._store.async_delay_save(self._data, SAVE_DELAY)
        async_dispatcher_send(self.hass, SIGNAL_CHANGED)

    @property
    def enabled(self) -> bool:
        """Return whether prices were turned on."""
        return bool(self.entry.options.get(CONF_PRICES, DEFAULT_PRICES))

    @property
    def pause(self) -> dict[str, Any] | None:
        """Return why and until when the site isn't asked."""
        if self._pause and self._pause["until"] > time.time():
            return self._pause
        return None

    @callback
    def state(self) -> dict[str, Any]:
        """Return what the cards show."""
        return {
            "enabled": self.enabled,
            "pause": self.pause,
            "links": {
                key: {part: link.get(part) for part in ("title", "shops", "day", "promo")}
                for key, link in self._links.items()
            }
            if self.enabled
            else {},
        }

    # Requests

    @callback
    def _stop_asking(self, why: str, seconds: float, detail: str) -> PriceError:
        self._pause = {"why": why, "until": time.time() + seconds, "detail": detail}
        _LOGGER.warning("The price site is left alone for %.0f h: %s", seconds / HOUR, detail)
        self._changed()
        return PriceError(why)

    async def _ask(self, path: str, params: dict[str, str] | None = None) -> Any:
        """Ask one thing at a time; a refusal is accepted, never worked around."""
        async with self._lock:
            await asyncio.sleep(max(self._next_request - time.monotonic(), 0))
            if self.pause:
                raise PriceError(self.pause["why"])
            what = path.split("/", 2)[1] + ("" if params else "/id")
            try:
                async with async_get_clientsession(self.hass).get(
                    f"{API_URL}{path}", params=params, timeout=TIMEOUT
                ) as response:
                    status = response.status
                    is_json = response.content_type == "application/json"
                    if status == 404:
                        return None
                    if status in REFUSED:
                        wait = response.headers.get("Retry-After", "")
                        seconds = max(int(wait), HOUR) if wait.isdecimal() else 24 * HOUR
                        raise self._stop_asking(
                            "closed", min(seconds, 7 * 24 * HOUR), f"{what}, HTTP {status}"
                        )
                    if status >= 500:
                        raise self._stop_asking("down", HOUR, f"{what}, HTTP {status}")
                    answer = await response.json() if status == 200 and is_json else None
                    if not isinstance(answer, dict):
                        # A web page instead of data, such as a CAPTCHA: a refusal too.
                        raise self._stop_asking(
                            "closed", 24 * HOUR, f"{what}, HTTP {status}, no data"
                        )
                    return answer
            except (aiohttp.ClientError, TimeoutError, ValueError) as err:
                raise self._stop_asking("down", HOUR, f"{what}, {type(err).__name__}") from err
            finally:
                self._next_request = time.monotonic() + SPACING

    async def async_search(self, query: str) -> list[dict[str, Any]]:
        """Return products for the search window."""
        key = fold(query)
        cached = self._searches.get(key)
        if cached and cached[0] > time.monotonic():
            products = cached[1]
        else:
            answer = await self._ask("/products", {"q": query, "page_size": "30"})
            products = best_matches((answer or {}).get("products"), query)
            if len(self._searches) >= 50:
                self._searches.clear()
                self._found.clear()
            self._searches[key] = (time.monotonic() + SEARCH_MEMORY, products)
            self._found.update({product["id"]: product for product in products})
        return [
            {
                "id": product["id"],
                "title": title(product),
                "prices": [shop[1] for shop in digest(product)["shops"]],
            }
            for product in products
        ]

    # Links

    @callback
    def async_link(self, name: str, product_id: str, product_title: str) -> None:
        """Link an item. The search already brought today's prices."""
        product = self._found.get(product_id)
        link: dict[str, Any] = {
            "id": product_id,
            "title": title(product) if product else product_title,
            "at": time.time() if product else 0,  # 0: ask when the card is open
            **digest(product or {}),
        }
        self._links[fold(name)] = link
        self._changed()

    @callback
    def async_unlink(self, name: str) -> None:
        """Remove a link."""
        if self._links.pop(fold(name), None):
            self._changed()

    @callback
    def async_rename(self, old: str, new: str) -> None:
        """Let the link follow a renamed item."""
        if fold(new) not in self._links and (link := self._links.pop(fold(old), None)):
            self._links[fold(new)] = link
            self._changed()

    # Refreshing

    def _due(self) -> str | None:
        """Return an item whose prices are from before the last overnight change."""
        since = dt_util.now().replace(hour=REFRESH_HOUR, minute=0, second=0, microsecond=0)
        if since > dt_util.now():
            since -= timedelta(days=1)
        every = int(self.entry.options.get(CONF_EVERY_DAYS, DEFAULT_EVERY_DAYS))
        limit = (since - timedelta(days=every - 1)).timestamp()
        return next(
            (
                key
                for key in self._wanted
                if key in self._links and self._links[key].get("at", 0) < limit
            ),
            None,
        )

    @callback
    def async_refresh(self, names: list[str]) -> None:
        """Refresh what is due among the items that someone is looking at."""
        self._wanted = {fold(name) for name in names}
        if not self.enabled or self.pause or (self._task and not self._task.done()):
            return
        if self._due():
            self._task = self.entry.async_create_background_task(
                self.hass, self._async_refresh(), f"{DOMAIN} refresh"
            )

    async def _async_refresh(self) -> None:
        while self.enabled and (key := self._due()):
            product_id = self._links[key]["id"]
            try:
                product = await self._ask(f"/products/{product_id}")
            except PriceError:
                return
            # The item may have been unlinked, renamed or relinked meanwhile.
            link = self._links.get(key)
            if link is None or link["id"] != product_id:
                continue
            link["at"] = time.time()
            if product:  # otherwise not in the catalogue now: keep the last prices
                link |= digest(product, link.get("past"))
            self._changed()
