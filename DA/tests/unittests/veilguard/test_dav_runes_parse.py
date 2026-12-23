"""Unit tests for dav_parse_runes.py."""
import pytest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from conftest import load_module

parser = load_module(
    "DA/Veilguard/runes/runes_json/dav_parse_runes.py",
    "dav_parse_runes",
)


def test_normalise_strips_whitespace():
    raw = [
        {
            "name": "  Scourge  ",
            "active_ability": " Deal fire damage ",
            "passive_ability": "Burn on hit",
            "location": " Bought from Fletcher ",
        }
    ]
    result = parser.parse_runes(raw)
    assert len(result) == 1
    assert result[0]["name"] == "Scourge"
    assert result[0]["active_ability"] == "Deal fire damage"
    assert result[0]["passive_ability"] == "Burn on hit"
    assert result[0]["location"] == "Bought from Fletcher"


def test_sorted_by_name():
    raw = [
        {"name": "Zeal", "active_ability": "A", "passive_ability": "B", "location": "C"},
        {"name": "Aeon", "active_ability": "D", "passive_ability": "E", "location": "F"},
    ]
    result = parser.parse_runes(raw)
    assert result[0]["name"] == "Aeon"
    assert result[1]["name"] == "Zeal"


def test_empty_input():
    assert parser.parse_runes([]) == []


def test_skips_missing_name():
    raw = [
        {"name": "", "active_ability": "A", "passive_ability": "B", "location": "C"},
        {"name": "Scourge", "active_ability": "X", "passive_ability": "Y", "location": "Z"},
    ]
    result = parser.parse_runes(raw)
    assert len(result) == 1
    assert result[0]["name"] == "Scourge"


def test_all_four_fields_present():
    raw = [{"name": "Test", "active_ability": "X", "passive_ability": "Y", "location": "Z"}]
    result = parser.parse_runes(raw)
    keys = set(result[0].keys())
    assert keys == {"name", "active_ability", "passive_ability", "location"}


def test_deduplicates_case_insensitive():
    # Wiki DPL pages may emit two rows for the same rune differing only in capitalization
    raw = [
        {"name": "Crush", "active_ability": "No armor penalty vs armor for 20s.", "passive_ability": "+10% damage vs. armor", "location": "Treviso"},
        {"name": "Crush", "active_ability": "No armor penalty vs Armor for 20s.", "passive_ability": "+10% damage vs. Armor", "location": "Treviso"},
    ]
    result = parser.parse_runes(raw)
    assert len(result) == 1
    assert result[0]["name"] == "Crush"
