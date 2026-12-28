"""Tests for the price rules. They need no Home Assistant."""

from datetime import date
import importlib.util
from pathlib import Path

ROOT = Path(__file__).parents[1] / "custom_components" / "shopping_search"
spec = importlib.util.spec_from_file_location("prices", ROOT / "prices.py")
prices = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prices)

TODAY = date(2026, 12, 27)


def product(price=2.0, **extra):
    """Return a product as the site sends it, with one Greek and one foreign shop."""
    offer = {"retailer": "lidl", "price": price, "is_discount": False, "country": "GR"}
    offer["last_updated"] = f"{TODAY}T00:00:00"
    foreign = offer | {"retailer": "auchan", "price": 1.0, "country": "FR"}
    return {"id": "a" * 32, "name": " Γάλα  1lt", "retailer_prices": [offer, foreign], **extra}


def test_fold_ignores_accents_case_and_final_sigma():
    assert prices.fold("  ΤΥΡΌΣ  Φέτας ") == "τυροσ φετασ"


def test_only_greek_shops():
    result = prices.digest(product())
    assert result["shops"] == [["lidl", 2.0, prices.NORMAL, None]]
    assert result["day"] == "2026-12-27"


def test_marked_sale():
    item = product()
    item["retailer_prices"][0]["is_discount"] = True
    assert prices.digest(item)["shops"][0][2] == prices.ON_SALE


def test_drop_needs_a_week_of_memory():
    long, short = {"lidl": [["2026-12-01", 3.0]]}, {"lidl": [["2026-12-24", 3.0]]}
    assert prices.digest(product(), long)["shops"] == [["lidl", 2.0, prices.DROPPED, 3.0]]
    assert prices.digest(product(), short)["shops"][0][2] == prices.NORMAL


def test_long_standing_low_price_is_no_drop():
    before = {"lidl": [["2026-11-20", 3.0], ["2026-12-02", 2.0]]}
    assert prices.digest(product(), before)["shops"][0][2] == prices.NORMAL


def test_memory_keeps_changes_only():
    past = prices.digest(product(), {"lidl": [["2026-10-01", 9.0], ["2026-11-01", 2.0]]})["past"]
    assert past == {"lidl": [["2026-11-01", 2.0]]}


def test_scheme():
    item = product(price_drop=True, price_drop_percentage=8.3, price_drop_end="2027-01-01")
    assert prices.digest(item)["promo"] == ["price_drop", 8.3, None, "2027-01-01"]


def test_broken_answers():
    assert prices.digest({"retailer_prices": [None, {"country": "GR", "price": "x"}]})["shops"] == []
    assert prices.best_matches([None, {"id": "../x"}, 3], "x") == []
    assert prices.best_matches(None, "x") == []


def test_best_match_first():
    items = [product(id="b" * 32, name="Τυρί"), product(name="Γάλα Δέλτα")]
    assert prices.best_matches(items, "γαλα δελτα")[0]["name"] == "Γάλα Δέλτα"


def test_ready_needs_most_shops():
    item = product()
    assert prices.digest(item)["ready"] is True
    late = {"country": "GR", "price": 1.0, "last_updated": "2026-12-26T00:00:00"}
    item["retailer_prices"] += [late | {"retailer": "a"}, late | {"retailer": "b"}]
    assert prices.digest(item)["ready"] is False
