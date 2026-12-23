"""Unit tests for dav_parse_caretaker.py."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from conftest import load_module

parser = load_module(
    "DA/Veilguard/caretaker/caretaker_json/dav_parse_caretaker.py",
    "dav_parse_caretaker",
)

_parse_exchanges      = parser._parse_exchanges
_parse_merchants_json = parser._parse_merchants_json
parse_caretaker_ranks = parser.parse_caretaker_ranks
parse_mementos        = parser.parse_mementos
parse_materials       = parser.parse_materials


# ── _parse_exchanges ──────────────────────────────────────────────────────────

def test_parse_exchanges_single():
    line = "3 for {{DATVCurrency|type=Heartwood|10}}"
    result = _parse_exchanges(line)
    assert result == [["Heartwood", 10, 3]]


def test_parse_exchanges_multiple():
    line = "5 for {{DATVCurrency|type=Fade-Touched Ore|5}}, 3 for {{DATVCurrency|type=Fade-Touched Crystal|5}}"
    result = _parse_exchanges(line)
    assert len(result) == 2
    assert result[0] == ["Fade-Touched Ore", 5, 5]
    assert result[1] == ["Fade-Touched Crystal", 5, 3]


def test_parse_exchanges_empty():
    assert _parse_exchanges("some text without template") == []


# ── _parse_merchants_json ─────────────────────────────────────────────────────

def test_parse_merchants_json_basic():
    text = "* [[Andreas]] - 5 for {{DATVCurrency|type=Heartwood|10}}"
    result = _parse_merchants_json(text)
    assert "Andreas" in result
    assert result["Andreas"] == [["Heartwood", 10, 5]]


def test_parse_merchants_json_multiple_merchants():
    text = (
        "* [[Wisp Merchant]] - 5 for {{DATVCurrency|type=Etheric Remnant|5}}\n"
        "* [[Andreas]] - 3 for {{DATVCurrency|type=Fade-Touched Ore|5}}"
    )
    result = _parse_merchants_json(text)
    assert "Wisp Merchant" in result
    assert "Andreas" in result


def test_parse_merchants_json_empty():
    assert _parse_merchants_json("") == {}


# ── parse_caretaker_ranks ─────────────────────────────────────────────────────

def test_parse_caretaker_ranks_passthrough():
    raw = [{"rank": 1, "caretaker_power_needed": 0}, {"rank": 2, "caretaker_power_needed": 15}]
    result = parse_caretaker_ranks(raw)
    assert result == [{"rank": 1, "caretaker_power_needed": 0}, {"rank": 2, "caretaker_power_needed": 15}]


# ── parse_mementos ────────────────────────────────────────────────────────────

def test_parse_mementos_passthrough():
    raw = [{"name": "Rook's Compass", "location": "Starting area", "power": 5}]
    result = parse_mementos(raw)
    assert result == [{"name": "Rook's Compass", "location": "Starting area", "power": 5}]


# ── parse_materials ───────────────────────────────────────────────────────────

def test_parse_materials_builds_merchants_json():
    raw = [
        {
            "material": "Heartwood",
            "rarity": "Common",
            "merchants_text": "* [[Andreas]] - 3 for {{DATVCurrency|type=Fade-Touched Ore|5}}",
        }
    ]
    result = parse_materials(raw)
    assert len(result) == 1
    assert result[0]["material"] == "Heartwood"
    assert result[0]["rarity"] == "Common"
    assert "Andreas" in result[0]["merchants"]
    assert result[0]["merchants"]["Andreas"] == [["Fade-Touched Ore", 5, 3]]


def test_parse_materials_empty_merchants():
    raw = [{"material": "Vhenadahl's Tears", "rarity": "Rare", "merchants_text": ""}]
    result = parse_materials(raw)
    assert result[0]["merchants"] == {}
