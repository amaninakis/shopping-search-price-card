"""What the price site's answers mean. No Home Assistant code in here."""

from __future__ import annotations

from datetime import date, timedelta
import re
from statistics import median_high
from typing import Any
import unicodedata

MEMORY_DAYS = 45  # how long past prices are remembered
MIN_DAYS = 7  # days of memory needed before a price counts as "usual"
DROP = 0.95  # 5 % under the usual price counts as a drop
COUNTRY = "GR"

NORMAL, ON_SALE, DROPPED = 0, 1, 2

# National schemes that the site marks per product, not per shop.
SCHEMES = ("giortes_gia_olous", "price_drop")

_VALID_ID = re.compile(r"[\w-]{8,64}", re.ASCII)


def fold(text: str | None) -> str:
    """Ignore case, accents, final sigma and extra spaces, like the card does."""
    plain = "".join(
        char
        for char in unicodedata.normalize("NFD", text or "")
        if not "\u0300" <= char <= "\u036f"
    )
    return " ".join(plain.lower().replace("ς", "σ").split())


def valid_id(value: Any) -> bool:
    """Return whether this can be a product id."""
    return isinstance(value, str) and _VALID_ID.fullmatch(value) is not None


def _is_price(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0


def _offers(product: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        offer
        for offer in product.get("retailer_prices") or []
        if isinstance(offer, dict)
        and offer.get("country") == COUNTRY
        and isinstance(offer.get("retailer"), str)
        and _is_price(offer.get("price"))
    ]


def _parse_day(value: Any) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def usual_price(known: list[list[Any]], today: date) -> float | None:
    """Return the middle price of the period, counting every day a price stood."""
    start = today - timedelta(days=MEMORY_DAYS - 1)
    end = today + timedelta(days=1)
    days: list[float] = []
    for index, (day, price) in enumerate(known):
        since = max(date.fromisoformat(day), start)
        until = date.fromisoformat(known[index + 1][0]) if index + 1 < len(known) else end
        days += [price] * max((until - since).days, 0)
    return median_high(days) if len(days) >= MIN_DAYS else None


def remember(
    offers: list[dict[str, Any]], before: dict[str, list[list[Any]]], today: date
) -> dict[str, list[list[Any]]]:
    """Add today's prices to the memory: one entry per shop and change."""
    oldest = (today - timedelta(days=MEMORY_DAYS)).isoformat()
    past = {}
    for offer in offers:
        known = [list(entry) for entry in before.get(offer["retailer"], [])]
        if not known or (
            known[-1][1] != offer["price"] and known[-1][0] < today.isoformat()
        ):
            known.append([today.isoformat(), offer["price"]])
        # Keep the entry that was still valid when the period starts.
        while len(known) > 1 and known[1][0] <= oldest:
            known.pop(0)
        past[offer["retailer"]] = known
    return past


def digest(
    product: dict[str, Any], before: dict[str, list[list[Any]]] | None = None
) -> dict[str, Any]:
    """Reduce a product to what is stored.

    shops: [shop, price, NORMAL | ON_SALE | DROPPED, usual price or None]
    promo: [scheme, percent, first day, last day] or None
    ready: whether most shops already have the prices of that day
    """
    offers = _offers(product)
    days = [day for offer in offers if (day := _parse_day(offer.get("last_updated")))]
    if not days:
        return {"shops": [], "day": None, "ready": False, "past": before or {}, "promo": None}
    day = max(days)
    past = remember(offers, before or {}, day)

    shops = []
    for offer in offers:
        price = offer["price"]
        usual = usual_price(past[offer["retailer"]], day)
        dropped = usual is not None and price <= usual * DROP
        state = ON_SALE if offer.get("is_discount") is True else DROPPED if dropped else NORMAL
        shops.append([offer["retailer"], price, state, usual if dropped else None])

    promo = None
    for scheme in SCHEMES:
        if product.get(scheme) is True:
            percent = product.get(f"{scheme}_percentage")
            first, last = (_parse_day(product.get(f"{scheme}_{edge}")) for edge in ("start", "end"))
            promo = [
                scheme,
                percent if _is_price(percent) else None,
                first.isoformat() if first else None,
                last.isoformat() if last else None,
            ]
            break
    return {
        "shops": shops,
        "day": day.isoformat(),
        "ready": days.count(day) * 2 > len(offers),
        "past": past,
        "promo": promo,
    }


def best_matches(products: Any, query: str) -> list[dict[str, Any]]:
    """Return usable products, best match first: the site also sends loose ones."""
    unique = {
        product["id"]: product
        for product in (products if isinstance(products, list) else [])
        if isinstance(product, dict) and valid_id(product.get("id"))
    }
    words = fold(query).split()

    def score(product: dict[str, Any]) -> int:
        name = fold(f"{product.get('brand') or ''} {product.get('name') or ''}")
        return sum(word in name for word in words)

    return sorted(unique.values(), key=score, reverse=True)


def title(product: dict[str, Any]) -> str:
    """Return the product's name on one line."""
    return " ".join(str(product.get("name") or "").split())[:200]
