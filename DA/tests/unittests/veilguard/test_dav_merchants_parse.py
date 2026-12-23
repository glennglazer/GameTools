"""Unit tests for dav_parse_merchants.py and dav_scrape_merchants.py."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from conftest import load_module

scraper  = load_module(
    "DA/Veilguard/merchants/merchants_parse/dav_scrape_merchants.py",
    "dav_scrape_merchants",
)
parser = load_module(
    "DA/Veilguard/merchants/merchants_json/dav_parse_merchants.py",
    "dav_parse_merchants",
)

_parse_currency_cell = scraper._parse_currency_cell
parse_merchants      = parser.parse_merchants
parse_shop_ranks     = parser.parse_shop_ranks
parse_inventory      = parser.parse_inventory


# ── _parse_currency_cell ──────────────────────────────────────────────────────

def test_single_currency():
    cell = "{{DATVCurrency|type=gold|450}}"
    a1, c1, a2, c2 = _parse_currency_cell(cell)
    assert a1 == 450
    assert c1 == "gold"
    assert a2 is None
    assert c2 is None


def test_dual_currency():
    cell = "{{DATVCurrency|type=gold|450}} {{DATVCurrency|type=Flawless Crystal|10}}"
    a1, c1, a2, c2 = _parse_currency_cell(cell)
    assert a1 == 450
    assert c1 == "gold"
    assert a2 == 10
    assert c2 == "Flawless Crystal"


def test_no_currency():
    a1, c1, a2, c2 = _parse_currency_cell("No cost")
    assert a1 is None
    assert c1 is None


# ── parse_merchants ───────────────────────────────────────────────────────────

def test_parse_merchants_passthrough():
    raw = [
        {"name": "Amylia", "region": "Arlathan Forest",
         "location": "Veil Jumper Camp", "prerequisite": "Complete In Entropy's Grasp"}
    ]
    result = parse_merchants(raw)
    assert len(result) == 1
    assert result[0]["name"] == "Amylia"
    assert result[0]["region"] == "Arlathan Forest"


def test_parse_merchants_skips_missing_name():
    raw = [{"name": "", "region": "X", "location": "Y", "prerequisite": "Z"}]
    result = parse_merchants(raw)
    assert result == []


# ── parse_shop_ranks ──────────────────────────────────────────────────────────

def test_parse_shop_ranks_passthrough():
    raw = [{
        "merchant_name": "Amylia", "faction": "Veil Jumpers",
        "shop_rank": 1, "allied_strength": 50,
        "gold_cost": 500, "primary_material": "Vhenadahl's Tears",
        "secondary_material": None, "rare_material": None,
    }]
    result = parse_shop_ranks(raw)
    assert len(result) == 1
    assert result[0]["shop_rank"] == 1
    assert result[0]["secondary_material"] is None


# ── parse_inventory ───────────────────────────────────────────────────────────

def test_parse_inventory_basic():
    raw = [{
        "merchant_name": "Fletcher",
        "name": "Scourge",
        "category": "Rune",
        "type": "Rune",
        "amount_1": 450,
        "currency_type_1": "gold",
        "amount_2": 10,
        "currency_type_2": "Flawless Crystal",
    }]
    result = parse_inventory(raw)
    assert len(result) == 1
    assert result[0]["name"] == "Scourge"
    assert result[0]["amount_2"] == 10


def test_parse_inventory_skips_missing_amount():
    raw = [{"merchant_name": "X", "name": "Y", "category": "Z",
            "type": "T", "amount_1": None, "currency_type_1": "gold",
            "amount_2": None, "currency_type_2": None}]
    result = parse_inventory(raw)
    assert result == []
