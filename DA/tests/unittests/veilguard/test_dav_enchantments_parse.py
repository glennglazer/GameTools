"""Unit tests for dav_parse_enchantments.py."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from conftest import load_module

parser = load_module(
    "DA/Veilguard/enchantments/enchantments_json/dav_parse_enchantments.py",
    "dav_parse_enchantments",
)

parse_object_enchantments  = parser.parse_object_enchantments
parse_ability_enchantments = parser.parse_ability_enchantments


# ── parse_object_enchantments ─────────────────────────────────────────────────

def test_object_dedup():
    raw = [
        {"enchantment": "Burning", "shop_rank": 1, "pool": "Rook", "notes": None},
        {"enchantment": "Burning", "shop_rank": 1, "pool": "Rook", "notes": None},
    ]
    result = parse_object_enchantments(raw)
    assert len(result) == 1


def test_object_sorted_pool_rank_name():
    raw = [
        {"enchantment": "Zeal",    "shop_rank": 2, "pool": "Rook",       "notes": None},
        {"enchantment": "Burning", "shop_rank": 1, "pool": "Companions",  "notes": None},
        {"enchantment": "Arc",     "shop_rank": 1, "pool": "Rook",        "notes": None},
    ]
    result = parse_object_enchantments(raw)
    assert result[0]["pool"] == "Companions"
    assert result[1]["enchantment"] == "Arc"
    assert result[2]["enchantment"] == "Zeal"


def test_object_preserves_notes():
    raw = [{"enchantment": "X", "shop_rank": 1, "pool": "Rook", "notes": "Some note"}]
    result = parse_object_enchantments(raw)
    assert result[0]["notes"] == "Some note"


def test_object_null_notes():
    raw = [{"enchantment": "X", "shop_rank": 1, "pool": "Rook"}]
    result = parse_object_enchantments(raw)
    assert result[0]["notes"] is None


# ── parse_ability_enchantments ────────────────────────────────────────────────

def test_ability_single_enchantment():
    raw = [{"ability_name": "Fireball", "enchantment": "Burn Boost", "shop_rank": 1}]
    result = parse_ability_enchantments(raw)
    assert len(result) == 1
    assert result[0]["enchantment_1"] == "Burn Boost"
    assert result[0]["enchantment_2"] is None
    assert result[0]["shop_rank"] == 1


def test_ability_two_enchantments_ordered_by_rank():
    raw = [
        {"ability_name": "Fireball", "enchantment": "Burn II",    "shop_rank": 2},
        {"ability_name": "Fireball", "enchantment": "Burn Boost", "shop_rank": 1},
    ]
    result = parse_ability_enchantments(raw)
    assert len(result) == 1
    assert result[0]["enchantment_1"] == "Burn Boost"   # lower rank first
    assert result[0]["enchantment_2"] == "Burn II"
    assert result[0]["shop_rank"] == 1


def test_ability_groups_by_name():
    raw = [
        {"ability_name": "Fireball", "enchantment": "Burn Boost", "shop_rank": 1},
        {"ability_name": "Ice Shard", "enchantment": "Chill",     "shop_rank": 1},
    ]
    result = parse_ability_enchantments(raw)
    assert len(result) == 2
    names = {r["ability_name"] for r in result}
    assert names == {"Fireball", "Ice Shard"}


def test_ability_universal_name():
    raw = [{"ability_name": "Universal", "enchantment": "Swift", "shop_rank": 1}]
    result = parse_ability_enchantments(raw)
    assert result[0]["ability_name"] == "Universal"
