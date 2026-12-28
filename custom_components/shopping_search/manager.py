"""Keeps the price links and asks the price site, as rarely as possible."""

from __future__ import annotations

import asyncio
from collections import deque
from contextlib import suppress
from datetime import datetime, timedelta
import logging
import random
import time
from typing import Any

import aiohttp

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_time_interval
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
# The site publishes a day's prices bit by bit, from about 5:00 to 10:00.
REFRESH_HOUR = 6  # the daily round, ready before most people open the list
SECOND_HOUR = 10  # once more, only for products that weren't published yet
SPREAD = 60  # minutes over which different homes start, so they don't all ask at once
CHECK_EVERY = timedelta(minutes=10)  # how often to see whether something is due
SPACING = 5.0  # seconds between any two requests
WINDOW = 300.0  # the site counts requests over about five minutes
BURST = 3  # requests per window for an open list; the morning round uses one
UNUSED_AFTER = 14 * 24 * HOUR  # a list nobody opened for so long isn't refreshed
SEARCH_MEMORY = HOUR  # seconds a search result is reused
TIMEOUT = aiohttp.ClientTimeout(total=20)
# A refusal is waited out, twice as long each time it happens again.
FIRST_WAIT = {403: HOUR, 429: HOUR / 4}
LONGEST_WAIT = 24 * HOUR
REFUSED = (401, 403, 429, 451)


class PriceError(Exception):
    """The price site can't be asked now: "closed" (refused), "limited" or "down"."""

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
        self._lists: dict[str, float] = {}  # to-do list -> when a card last showed it
        self._minute = random.randrange(SPREAD)  # after REFRESH_HOUR, kept per home
        self._refusals = 0
        self._recent: deque[float] = deque(maxlen=BURST)
        self._opened: set[str] = set()  # items someone is waiting for
        self._wake = asyncio.Event()
        self._task: asyncio.Task[None] | None = None

    async def async_load(self) -> None:
        """Load the links."""
        if data := await self._store.async_load():
            self._links = data.get("links", {})
            for link in self._links.values():  # the clock may have been wrong once
                link["at"] = min(link["at"], time.time())
            self._pause = data.get("pause")
            self._lists = data.get("lists", {})
            self._minute = data.get("minute", self._minute)
            self._refusals = data.get("refusals", 0)
        self.entry.async_on_unload(
            async_track_time_interval(self.hass, self._async_check, CHECK_EVERY)
        )

    async def async_save_now(self) -> None:
        """Write pending changes before unloading."""
        await self._store.async_save(self._data())

    @callback
    def _data(self) -> dict[str, Any]:
        return {
            "links": self._links,
            "pause": self._pause,
            "lists": self._lists,
            "minute": self._minute,
            "refusals": self._refusals,
        }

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
            "since": self._limit(),  # prices checked before this are from an earlier day
            "links": {
                key: {part: link.get(part) for part in ("title", "shops", "day", "promo", "at")}
                for key, link in self._links.items()
            }
            if self.enabled
            else {},
        }

    async def async_status(self) -> dict[str, Any]:
        """Return what the sensor shows, for the linked items on lists in use."""
        on_lists: set[str] = set()
        for entity_id in list(self._lists):
            active, checked = await self._async_items(entity_id)
            on_lists |= active | checked
        linked = [key for key in self._links if key in on_lists]
        waiting = [key for key in linked if self._links[key]["at"] < self._limit()]
        return {
            "last": max((link["at"] for link in self._links.values()), default=0),
            "checked": len(linked) - len(waiting),
            "linked": len(linked),
            "waiting": [self._links[key]["title"] or key for key in waiting],
            "problem": f"{self.pause['why']}: {self.pause['detail']}" if self.pause else None,
            "next_try": self.pause["until"] if self.pause else None,
        }

    # Requests

    @callback
    def _stop_asking(self, why: str, seconds: float, detail: str) -> PriceError:
        self._pause = {"why": why, "until": time.time() + seconds, "detail": detail}
        _LOGGER.warning("The price site is left alone for %.0f min: %s", seconds / 60, detail)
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
                        seconds = min(
                            FIRST_WAIT.get(status, LONGEST_WAIT) * 2 ** min(self._refusals, 8),
                            LONGEST_WAIT,
                        )
                        wait = response.headers.get("Retry-After", "")
                        if wait.isdecimal():  # the site says how long
                            seconds = min(max(int(wait), WINDOW), 7 * LONGEST_WAIT)
                        self._refusals += 1
                        raise self._stop_asking(
                            "limited" if status == 429 else "closed",
                            seconds,
                            f"{what}, HTTP {status}",
                        )
                    if status >= 500:
                        raise self._stop_asking("down", HOUR, f"{what}, HTTP {status}")
                    answer = await response.json() if status == 200 and is_json else None
                    if not isinstance(answer, dict):
                        # A web page instead of data, such as a CAPTCHA: a refusal too.
                        raise self._stop_asking(
                            "closed", LONGEST_WAIT, f"{what}, HTTP {status}, no data"
                        )
                    self._refusals = 0
                    return answer
            except (aiohttp.ClientError, TimeoutError, ValueError) as err:
                raise self._stop_asking("down", HOUR, f"{what}, {type(err).__name__}") from err
            finally:
                self._next_request = time.monotonic() + SPACING
                self._recent.append(time.monotonic())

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

    def _limit(self) -> float:
        """Return the time before which prices are from an earlier day."""
        now = dt_util.now()
        since = now.replace(hour=REFRESH_HOUR, minute=0, second=0, microsecond=0)
        if since > now:
            since -= timedelta(days=1)
        every = int(self.entry.options.get(CONF_EVERY_DAYS, DEFAULT_EVERY_DAYS))
        return (since - timedelta(days=every - 1)).timestamp()

    def _is_due(self, link: dict[str, Any]) -> bool:
        """Return whether a link's prices should be asked for now."""
        if link["at"] < self._limit():
            return True
        now = dt_util.now()
        second = now.replace(hour=SECOND_HOUR, minute=self._minute, second=0, microsecond=0)
        published = link.get("ready", True) and link.get("day") == now.date().isoformat()
        first_was_today = link["at"] >= now.replace(hour=0, minute=0, second=0).timestamp()
        return (
            now >= second > dt_util.utc_from_timestamp(link["at"])
            and first_was_today
            and not published
        )

    async def _async_items(self, entity_id: str) -> tuple[set[str], set[str]]:
        """Return the items on a list: those to buy, and those checked off."""
        try:
            answer = await self.hass.services.async_call(
                "todo",
                "get_items",
                {"entity_id": entity_id, "status": ["needs_action", "completed"]},
                blocking=True,
                return_response=True,
            )
        except HomeAssistantError:
            return set(), set()  # the list isn't available now
        items = ((answer or {}).get(entity_id) or {}).get("items", [])
        active: set[str] = set()
        checked: set[str] = set()
        for item in items:
            (active if item.get("status") == "needs_action" else checked).add(
                fold(item.get("summary"))
            )
        return active, checked - active

    async def _async_due(self) -> str | None:
        """Return the next item to ask for: opened lists, items to buy, the rest."""
        active: set[str] = set()
        checked: set[str] = set()
        for entity_id in list(self._lists):
            to_buy, done = await self._async_items(entity_id)
            active |= to_buy
            checked |= done
        due = [
            key
            for key, link in self._links.items()
            if (key in active or key in checked) and self._is_due(link)
        ]
        self._opened.intersection_update(due)
        return min(due, key=lambda key: (key not in self._opened, key not in active), default=None)

    async def async_opened(self, entity_id: str) -> None:
        """Get what is missing today for a list that someone is looking at."""
        now = time.time()
        if now - self._lists.get(entity_id, 0) > HOUR:
            self._lists[entity_id] = now
            self._store.async_delay_save(self._data, SAVE_DELAY)
        active, checked = await self._async_items(entity_id)
        due = {key for key, link in self._links.items() if self._is_due(link)}
        if waiting := due & active:
            self._opened |= waiting
            self._wake.set()
        if due & (active | checked):
            self._start()

    async def _async_check(self, now: datetime) -> None:
        """Start the daily round in the morning, or continue it after a pause."""
        for entity_id, opened in list(self._lists.items()):
            if time.time() - opened > UNUSED_AFTER:
                del self._lists[entity_id]
        local = dt_util.now()
        if local.hour * 60 + local.minute >= REFRESH_HOUR * 60 + self._minute:
            self._start()

    @callback
    def _start(self) -> None:
        if not self.enabled or self.pause or (self._task and not self._task.done()):
            return
        self._task = self.entry.async_create_background_task(
            self.hass, self._async_refresh(), f"{DOMAIN} refresh"
        )

    def _wait(self, requests: int) -> float:
        """Return the seconds until fewer than this many requests are in the window."""
        if len(self._recent) < requests:
            return 0
        return self._recent[-requests] + WINDOW - time.monotonic()

    async def _async_refresh(self) -> None:
        """Ask for what is due, slowly. An open list may use a small burst."""
        while self.enabled and (key := await self._async_due()):
            if (wait := self._wait(BURST if key in self._opened else 1)) > 0:
                self._wake.clear()
                with suppress(TimeoutError):
                    async with asyncio.timeout(wait):
                        await self._wake.wait()
                continue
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
